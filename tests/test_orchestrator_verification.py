import pytest 

from src.agent.models import PlanStep, TaskPlan
from src.agent.orchestrator import Orchestrator
from src.agent.results import VerificationStatus
from src.verification.models import VerificationResult
from src.verification.snapshotter import WorkspaceSnapshotter 

class FakePlanner:
    def __init__(self):
        self.plan = TaskPlan(
            goal="Test workspace verification ",
            steps=[
                PlanStep(1, "Perform workspace operation", []),
            ],
        )

    def create_plan(self, user_request, telemetry=None):
        return self.plan

class FakeAgent:
    def __init__(self, action=None):
        self.action = action 

    def run(
            self,
            user_input,
            telemetry=None,
            step_id=None,
            on_file_change=None,
    ):
        if self.action is not None:
            self.action()

        return "Workspace operation completed. "

class FakeVerificationRunner:
    def __init__(self):
        self.call_count = 0
        self.workspace_roots = []

    def run(self, workspace_root):
        self.call_count += 1
        self.workspace_roots.append(workspace_root)

        return VerificationResult(
            status=VerificationStatus.VERIFIED,
            required=True,
            reason="tests_passed",
            message="All collected tests passed. ",
        )

@pytest.fixture
def verification_environment(tmp_path):
    snapshotter = WorkspaceSnapshotter(tmp_path)

    def create(action=None):
        verification_runner = FakeVerificationRunner()

        return Orchestrator(
            planner=FakePlanner(),
            agent=FakeAgent(action),
            snapshotter=snapshotter,
            verification_runner=verification_runner,
        )

    return tmp_path, snapshotter, create


#Pyhton source changes 

def test_python_file_creation_requires_verification(
        verification_environment,
):
    workspace, _, create = verification_environment

    def action():
        (workspace / "new_module.py").write_text(
            "print('hello')",
            encoding="utf-8",
        )

    result = create(action).run("Create a python module. ")

    verification = result.verification_result 

    assert verification.required is True 
    assert verification.status == VerificationStatus.VERIFIED
    assert verification.reason == "tests_passed"
    assert verification.diff.created == ("new_module.py",)

def test_python_file_modification_requires_verification(
    verification_environment,
):
    workspace, _, create = verification_environment

    source_file = workspace / "main.py"
    source_file.write_text("x = 1", encoding="utf-8")

    def action():
        source_file.write_text("x = 2", encoding="utf-8")

    orchestrator = create(action)

    runner = orchestrator.verification_runner 

    result = orchestrator.run("Modify the Python module.")

    verification = result.verification_result 

    assert runner.call_count == 1
    assert runner.workspace_roots == [workspace.resolve()]

    assert verification.required is True
    assert verification.status == VerificationStatus.VERIFIED
    assert verification.reason == "tests_passed"
    assert verification.diff.modified == ("main.py",)


def test_python_file_deletion_requires_verification(
    verification_environment,
):
    workspace, _, create = verification_environment

    source_file = workspace / "old_module.py"
    source_file.write_text("x = 1", encoding="utf-8")

    def action():
        source_file.unlink()

    result = create(action).run("Delete the old Python module.")

    verification = result.verification_result

    assert verification.required is True
    assert verification.status == VerificationStatus.VERIFIED
    assert verification.reason == "tests_passed"
    assert verification.diff.deleted == ("old_module.py",)


# ---------------------------------------------------------
# Changes that do not require verification
# ---------------------------------------------------------

def test_documentation_only_changes_do_not_require_verification(
    verification_environment,
):
    workspace, _, create = verification_environment

    def action():
        (workspace / "README.md").write_text(
            "# Updated documentation",
            encoding="utf-8",
        )

    result = create(action).run("Update documentation.")

    verification = result.verification_result

    assert verification.required is False
    assert verification.status == VerificationStatus.NOT_VERIFIED
    assert verification.reason == "no_python_source_changes"
    assert verification.diff.created == ("README.md",)

def test_documentation_changes_skip_verification(
    verification_environment,
):
    workspace, _, create = verification_environment

    def action():
        (workspace / "README.md").write_text(
            "# Updated documentation",
            encoding="utf-8",
        )

    orchestrator = create(action)

    runner = orchestrator.verification_runner 

    result = orchestrator.run("Update the documentation.")

    verification = result.verification_result

    assert runner.call_count == 0
    assert verification.required is False
    assert verification.status == VerificationStatus.NOT_VERIFIED
    assert verification.reason == "no_python_source_changes"


def test_no_workspace_changes_do_not_require_verification(
    verification_environment,
):
    _, _, create = verification_environment

    result = create().run("Inspect the workspace.")

    verification = result.verification_result

    assert verification.required is False
    assert verification.status == VerificationStatus.NOT_VERIFIED
    assert verification.reason == "no_python_source_changes"
    assert verification.diff.created == ()
    assert verification.diff.modified == ()
    assert verification.diff.deleted == ()


# ---------------------------------------------------------
# Incomplete snapshots
# ---------------------------------------------------------

def test_incomplete_final_snapshot_is_inconclusive(
    verification_environment,
):
    workspace, _, create = verification_environment

    def action():
        (workspace / ".env").write_text(
            "SECRET=value",
            encoding="utf-8",
        )

    result = create(action).run("Create a configuration file.")

    verification = result.verification_result

    assert verification.required is True
    assert verification.status == VerificationStatus.INCONCLUSIVE
    assert verification.reason == "incomplete_workspace_snapshot"
    assert verification.diff is None
    assert verification.errors


def test_incomplete_baseline_snapshot_is_inconclusive(
    verification_environment,
):
    workspace, _, create = verification_environment

    # Create a sensitive file before baseline capture.
    (workspace / ".env").write_text(
        "SECRET=value",
        encoding="utf-8",
    )

    result = create().run("Inspect the workspace.")

    verification = result.verification_result

    assert verification.required is True
    assert verification.status == VerificationStatus.INCONCLUSIVE
    assert verification.reason == "incomplete_workspace_snapshot"
    assert verification.diff is None
    assert verification.errors


# ---------------------------------------------------------
# Unexpected snapshot errors
# ---------------------------------------------------------

def test_final_snapshot_error_is_inconclusive(
    verification_environment,
    monkeypatch,
):
    _, snapshotter, create = verification_environment

    original_create_snapshot = snapshotter.create_snapshot
    call_count = 0

    def failing_create_snapshot():
        nonlocal call_count
        call_count += 1

        # First call: baseline snapshot.
        # Second call: final snapshot.
        if call_count == 2:
            raise OSError("Simulated snapshot failure.")

        return original_create_snapshot()

    monkeypatch.setattr(
        snapshotter,
        "create_snapshot",
        failing_create_snapshot,
    )

    result = create().run("Inspect the workspace.")

    verification = result.verification_result

    assert verification.required is True
    assert verification.status == VerificationStatus.INCONCLUSIVE
    assert verification.reason == "workspace_comparison_failed"
    assert verification.diff is None
    assert any(
        "Simulated snapshot failure." in error
        for error in verification.errors
    )

def test_explicit_test_request_runs_when_baseline_snapshot_fails(
    verification_environment,
    monkeypatch,
):
    _, snapshotter, create = verification_environment
    orchestrator = create()
    runner = orchestrator.verification_runner

    def fail_snapshot():
        raise OSError("Baseline snapshot failed.")

    monkeypatch.setattr(
        snapshotter,
        "create_snapshot",
        fail_snapshot,
    )

    result = orchestrator.run(
        "Review the documentation.",
        run_tests=True,
    )

    verification = result.verification_result

    assert runner.call_count == 1
    assert verification.status == VerificationStatus.VERIFIED
    assert verification.reason == "tests_passed"
    assert verification.required is True
    assert verification.diff is None
    assert any(
        "Baseline snapshot failed." in error
        for error in verification.errors
    )

def test_explicit_test_request_runs_when_final_snapshot_fails(
    verification_environment,
    monkeypatch,
):
    _, snapshotter, create = verification_environment
    orchestrator = create()
    runner = orchestrator.verification_runner

    original_create_snapshot = snapshotter.create_snapshot
    call_count = 0

    def fail_final_snapshot():
        nonlocal call_count
        call_count += 1

        if call_count == 2:
            raise OSError("Final snapshot failed.")

        return original_create_snapshot()

    monkeypatch.setattr(
        snapshotter,
        "create_snapshot",
        fail_final_snapshot,
    )

    result = orchestrator.run(
        "Review the documentation.",
        run_tests=True,
    )

    verification = result.verification_result

    assert runner.call_count == 1
    assert verification.status == VerificationStatus.VERIFIED
    assert verification.reason == "tests_passed"
    assert verification.required is True
    assert verification.diff is None
    assert any(
        "Final snapshot failed." in error
        for error in verification.errors
    )

def test_snapshot_failure_without_explicit_request_is_inconclusive(
    verification_environment,
    monkeypatch,
):
    _, snapshotter, create = verification_environment
    orchestrator = create()
    runner = orchestrator.verification_runner

    original_create_snapshot = snapshotter.create_snapshot
    call_count = 0

    def fail_final_snapshot():
        nonlocal call_count
        call_count += 1

        if call_count == 2:
            raise OSError("Final snapshot failed.")

        return original_create_snapshot()

    monkeypatch.setattr(
        snapshotter,
        "create_snapshot",
        fail_final_snapshot,
    )

    result = orchestrator.run("Review the documentation.")

    verification = result.verification_result

    assert runner.call_count == 0
    assert verification.status == VerificationStatus.INCONCLUSIVE
    assert verification.required is True
    assert verification.reason == "workspace_comparison_failed"
    assert "Final snapshot failed." in verification.errors[0]




