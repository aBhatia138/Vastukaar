from pathlib import Path
import pytest

from src.agent.models import (
    PlanStep,
    TaskPlan,
    StepStatus,
    OrchestrationStatus,
)

from src.agent.orchestrator import Orchestrator

from src.agent.results import (
    ExecutionStatus,
    VerificationStatus,
    StepResult,
    FileChange,
    FileChangeType
)
from src.verification.snapshotter import WorkspaceSnapshotter

@pytest.fixture
def orchestrator_factory(tmp_path):
    snapshotter = WorkspaceSnapshotter(tmp_path)

    def create(
        planner,
        agent,
        max_agent_calls=20,
    ):
        return Orchestrator(
            planner=planner,
            agent=agent,
            snapshotter=snapshotter,
            max_agent_calls=max_agent_calls,
        )

    return create


class FakePlanner:

    def __init__(self, plan):
        self.plan = plan
        self.calls = []

    def create_plan(self, user_request, telemetry=None):
        self.calls.append(user_request)
        return self.plan


class FakeAgent:

    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []
        self.callback_errors = []

    def run(self, user_input, telemetry=None, step_id=None, 
            on_file_change=None):
        self.calls.append({
            "user_input": user_input,
            "telemetry": telemetry,
            "step_id": step_id,
            "on_file_change": on_file_change
        })

        if not self.responses:
            raise RuntimeError("No more fake responses available.")

        response = self.responses.pop(0)

        if isinstance(response, Exception):
            raise response

        #Allow the tests to simulate file changes during Agent execution
        if isinstance(response, dict) and "file_changes" in response:
            for file_change in response["file_changes"]:
                if on_file_change is not None:
                    try:
                        on_file_change(file_change)
                    except Exception as e:
                        self.callback_errors.append(e)

            if isinstance(response.get("exception"), Exception):
                raise response["exception"]

            return response.get("agent_response")

        return response


def create_plan():
    return TaskPlan(
        goal="Inspect the repository",
        steps=[
            PlanStep(1, "Inspect repository", []),
            PlanStep(2, "Identify failing tests", [1]),
            PlanStep(3, "Inspect dependencies", []),
        ],
    )


# ---------------------------------------------------------
# Plan generation
# ---------------------------------------------------------

def test_orchestrator_generates_plan(orchestrator_factory):
    plan = create_plan()
    planner = FakePlanner(plan)
    agent = FakeAgent(["Step completed."] * 3)

    orchestrator = orchestrator_factory(planner, agent)

    result = orchestrator.run("Inspect my repository.")

    assert planner.calls == ["Inspect my repository."]
    assert result.plan is plan


# ---------------------------------------------------------
# Successful execution
# ---------------------------------------------------------

def test_orchestrator_completes_all_steps(orchestrator_factory):
    planner = FakePlanner(create_plan())

    agent = FakeAgent([
        "Repository inspected.",
        "Failing tests identified.",
        "Dependencies inspected.",
    ])

    orchestrator = orchestrator_factory(planner, agent)

    result = orchestrator.run("Inspect my repository.")

    assert result.status == OrchestrationStatus.COMPLETED
    assert len(result.completed_steps) == 3
    assert len(result.failed_steps) == 0
    assert len(result.blocked_steps) == 0

    assert [
        call["step_id"] for call in agent.calls
    ] == [1, 2, 3]


def test_orchestrator_executes_steps_in_dependency_order(orchestrator_factory):
    planner = FakePlanner(create_plan())

    agent = FakeAgent([
        "Repository inspected.",
        "Failing tests identified.",
        "Dependencies inspected.",
    ])

    orchestrator = orchestrator_factory(planner, agent)

    orchestrator.run("Inspect my repository.")

    assert len(agent.calls) == 3

    assert "Inspect repository" in agent.calls[0]["user_input"]
    assert "Identify failing tests" in agent.calls[1]["user_input"]
    assert "Inspect dependencies" in agent.calls[2]["user_input"]


def test_orchestrator_passes_correct_step_id_to_agent(orchestrator_factory):
    planner = FakePlanner(create_plan())

    agent = FakeAgent([
        "Repository inspected.",
        "Failing tests identified.",
        "Dependencies inspected.",
    ])

    orchestrator = orchestrator_factory(planner, agent)

    result = orchestrator.run("Inspect my repository.")

    assert result.status == OrchestrationStatus.COMPLETED
    assert len(agent.calls) == 3

    assert [
        call["step_id"] for call in agent.calls
    ] == [1, 2, 3]


# ---------------------------------------------------------
# Input validation
# ---------------------------------------------------------

def test_orchestrator_rejects_empty_request(orchestrator_factory):
    planner = FakePlanner(create_plan())
    agent = FakeAgent([])

    orchestrator = orchestrator_factory(planner, agent)

    with pytest.raises(ValueError):
        orchestrator.run("")


# ---------------------------------------------------------
# Failure handling
# ---------------------------------------------------------

def test_orchestrator_continues_independent_steps_after_failure(orchestrator_factory):
    planner = FakePlanner(create_plan())

    agent = FakeAgent([
        RuntimeError("Repository inspection failed."),
        "Dependencies inspected successfully.",
    ])

    orchestrator = orchestrator_factory(planner, agent)

    result = orchestrator.run("Inspect my repository.")

    assert result.status == OrchestrationStatus.PARTIAL_FAILURE

    assert result.plan.steps[0].status == StepStatus.FAILED
    assert result.plan.steps[1].status == StepStatus.BLOCKED
    assert result.plan.steps[2].status == StepStatus.COMPLETED

    assert len(agent.calls) == 2


def test_orchestrator_rejects_empty_agent_response(orchestrator_factory):
    planner = FakePlanner(create_plan())

    agent = FakeAgent([
        "",
        "Dependencies inspected successfully.",
    ])

    orchestrator = orchestrator_factory(planner, agent)

    result = orchestrator.run("Inspect my repository.")

    assert result.status == OrchestrationStatus.PARTIAL_FAILURE

    assert result.plan.steps[0].status == StepStatus.FAILED
    assert result.plan.steps[1].status == StepStatus.BLOCKED
    assert result.plan.steps[2].status == StepStatus.COMPLETED


def test_orchestrator_stops_when_agent_call_budget_is_exhausted(orchestrator_factory):
    planner = FakePlanner(create_plan())

    agent = FakeAgent([
        "Repository inspected successfully.",
        "This response should never be used.",
    ])

    orchestrator = orchestrator_factory(
        planner=planner,
        agent=agent,
        max_agent_calls=1,
    )

    result = orchestrator.run("Inspect my repository.")

    assert result.status == OrchestrationStatus.BUDGET_EXHAUSTED

    assert len(agent.calls) == 1

    assert result.plan.steps[0].status == StepStatus.COMPLETED
    assert result.plan.steps[1].status == StepStatus.PENDING
    assert result.plan.steps[2].status == StepStatus.PENDING


def test_orchestrator_reports_total_failure(orchestrator_factory):
    planner = FakePlanner(create_plan())

    agent = FakeAgent([
        RuntimeError("Repository inspection failed."),
        RuntimeError("Dependency inspection failed."),
    ])

    orchestrator = orchestrator_factory(planner, agent)

    result = orchestrator.run("Inspect my repository.")

    assert result.status == OrchestrationStatus.FAILED

    assert result.plan.steps[0].status == StepStatus.FAILED
    assert result.plan.steps[1].status == StepStatus.BLOCKED
    assert result.plan.steps[2].status == StepStatus.FAILED

    assert len(result.completed_steps) == 0


# ---------------------------------------------------------
# Telemetry integration
# ---------------------------------------------------------

def test_multiple_agent_calls_share_telemetry(orchestrator_factory):

    class TrackingAgent:

        def __init__(self):
            self.telemetry_objects = []
            self.step_ids = []

        def run(self, prompt, telemetry=None, step_id=None,
                on_file_change=None):
            self.telemetry_objects.append(telemetry)
            self.step_ids.append(step_id)

            return "Step completed successfully."

    planner = FakePlanner(
        TaskPlan(
            goal="Complete the test task.",
            steps=[
                PlanStep(1, "First step", []),
                PlanStep(2, "Second step", []),
            ],
        )
    )

    agent = TrackingAgent()

    orchestrator = orchestrator_factory(
        planner=planner,
        agent=agent,
    )

    result = orchestrator.run("Complete the test task.")

    # Both steps should have invoked the Agent.
    assert len(agent.telemetry_objects) == 2

    # Both calls must receive the same telemetry instance.
    first_telemetry = agent.telemetry_objects[0]

    assert first_telemetry is not None
    assert agent.telemetry_objects[1] is first_telemetry

    # The correct plan step ID must reach each Agent call.
    assert agent.step_ids == [1, 2]

    # The result should contain the telemetry summary.
    assert isinstance(result.telemetry_summary, dict)
    assert result.telemetry_summary["llm_request_count"] == 0


# ---------------------------------------------------------
# Structured execution results
# ---------------------------------------------------------

def test_orchestrator_records_successful_step_results(orchestrator_factory):
    planner = FakePlanner(create_plan())

    agent = FakeAgent([
        "Repository inspected.",
        "Failing tests identified.",
        "Dependencies inspected.",
    ])

    orchestrator = orchestrator_factory(planner, agent)

    result = orchestrator.run("Inspect my repository.")

    assert len(result.step_results) == 3

    for step_result in result.step_results:
        assert step_result.execution_status == ExecutionStatus.SUCCEEDED
        assert step_result.verification_status == VerificationStatus.NOT_VERIFIED
        assert step_result.attempt_number == 1
        assert step_result.agent_response is not None
        assert step_result.file_changes == []

def test_orchestrator_records_created_file_changes(orchestrator_factory):
    planner = FakePlanner(create_plan())

    agent = FakeAgent([
        {
            "file_changes": [
                FileChange(
                    relative_path="src/main.py",
                    change_type=FileChangeType.CREATED
                )
            ],
            "agent_response": "Created main.py. ",
        },
        "Tests inspected. ",
        "Dependencies inspected. ",
    ])   

    orchestrator = orchestrator_factory(planner, agent)

    result = orchestrator.run("Create a Python file.")

    first_step_result = result.step_results[0]

    assert first_step_result.execution_status == ExecutionStatus.SUCCEEDED

    assert first_step_result.file_changes == [
        FileChange(
            relative_path="src/main.py",
            change_type=FileChangeType.CREATED,
        )
    ]

#Test for multiple file changes
def test_orchestrator_records_multiple_file_changes(orchestrator_factory):

    planner = FakePlanner(create_plan())

    changes = [
        FileChange(
            relative_path="src/main.py",
            change_type=FileChangeType.CREATED,
        ),
        FileChange(
            relative_path="tests/test_main.py",
            change_type=FileChangeType.CREATED,
        ),
        FileChange(
            relative_path="README.md",
            change_type=FileChangeType.MODIFIED,
        ),
    ]

    agent = FakeAgent([
        {
            "file_changes": changes,
            "agent_response": "Created source and test files.",
        },
        "Tests inspected.",
        "Dependencies inspected.",
    ])

    orchestrator = orchestrator_factory(planner, agent)

    result = orchestrator.run("Create source and test files.")

    assert result.step_results[0].file_changes == changes

def test_orchestrator_preserves_file_changes_when_agent_fails(orchestrator_factory):
    planner = FakePlanner(create_plan())

    file_change = FileChange(
        relative_path="src/main.py",
        change_type=FileChangeType.CREATED,
    )

    agent = FakeAgent([
        {
            "file_changes": [file_change],
            "exception": RuntimeError(
                "Agent failed after modifying this file. "
            )
        },
        "Second step completed. ",
        "Third step completed. "
    ])

    orchestrator = orchestrator_factory(planner, agent)

    result = orchestrator.run("Create a Python file. ")

    first_step_result = result.step_results[0]

    assert first_step_result.execution_status == ExecutionStatus.FAILED
    assert first_step_result.file_changes == [file_change]
    assert first_step_result.error is not None

def test_orchestrator_keeps_file_changes_isolated_between_steps(orchestrator_factory):

    planner = FakePlanner(create_plan())

    first_change = FileChange(
        relative_path="src/main.py",
        change_type=FileChangeType.CREATED,
    )

    second_change = FileChange(
        relative_path="tests/test_main.py",
        change_type=FileChangeType.CREATED,
    )

    agent = FakeAgent([
        {
            "file_changes": [first_change],
            "agent_response": "Created main.py.",
        },
        {
            "file_changes": [second_change],
            "agent_response": "Created test_main.py.",
        },
        "Dependencies inspected.",
    ])

    orchestrator = orchestrator_factory(planner, agent)

    result = orchestrator.run("Create source and test files.")

    assert len(result.step_results) == 3

    assert result.step_results[0].file_changes == [first_change]

    assert result.step_results[1].file_changes == [second_change]

    assert result.step_results[2].file_changes == []

def test_orchestrator_records_agent_exception(orchestrator_factory):
    planner = FakePlanner(create_plan())

    agent = FakeAgent([
        RuntimeError("Repository inspection failed."),
        "Dependencies inspected successfully.",
    ])

    orchestrator = orchestrator_factory(planner, agent)

    result = orchestrator.run("Inspect my repository.")

    assert len(result.step_results) == 2

    failed_result = result.step_results[0]

    assert failed_result.step_id == 1
    assert failed_result.attempt_number == 1
    assert failed_result.execution_status == ExecutionStatus.FAILED
    assert failed_result.verification_status == VerificationStatus.NOT_VERIFIED
    assert "Repository inspection failed." in failed_result.error


def test_orchestrator_records_empty_agent_response(orchestrator_factory):
    planner = FakePlanner(create_plan())

    agent = FakeAgent([
        "",
        "Dependencies inspected successfully.",
    ])

    orchestrator = orchestrator_factory(planner, agent)

    result = orchestrator.run("Inspect my repository.")

    assert len(result.step_results) == 2

    failed_result = result.step_results[0]

    assert failed_result.execution_status == ExecutionStatus.FAILED
    assert failed_result.error == (
        "Agent returned an empty or invalid response."
    )


def test_orchestrator_returns_structured_results(orchestrator_factory):
    planner = FakePlanner(create_plan())

    agent = FakeAgent([
        "Repository inspected.",
        "Failing tests identified.",
        "Dependencies inspected.",
    ])

    orchestrator = orchestrator_factory(planner, agent)

    result = orchestrator.run("Inspect my repository.")

    assert all(
        isinstance(item, StepResult)
        for item in result.step_results
    )

    # ExecutionContext.step_results is the single source
    # of execution-attempt history.
    assert not hasattr(result, "execution_history")


# ---------------------------------------------------------
# Final orchestration status
# ---------------------------------------------------------

def test_final_status_requires_all_steps_completed(orchestrator_factory):
    plan = create_plan()

    plan.steps[0].status = StepStatus.COMPLETED
    plan.steps[1].status = StepStatus.COMPLETED
    plan.steps[2].status = StepStatus.PENDING

    status, message = Orchestrator._determine_final_status(plan)

    assert status == OrchestrationStatus.STALLED
    assert "unfinished" in message.lower()


def test_final_status_is_stalled_for_in_progress_step(orchestrator_factory):
    plan = create_plan()

    plan.steps[0].status = StepStatus.COMPLETED
    plan.steps[1].status = StepStatus.IN_PROGRESS

    status, _ = Orchestrator._determine_final_status(plan)

    assert status == OrchestrationStatus.STALLED


def test_final_status_is_completed_only_when_every_step_completed(orchestrator_factory):
    plan = create_plan()

    for step in plan.steps:
        step.status = StepStatus.COMPLETED

    status, message = Orchestrator._determine_final_status(plan)

    assert status == OrchestrationStatus.COMPLETED

    assert message == (
        "All plan steps were executed successfully. "
        "Independent verification has not yet been performed. "
    )


# ---------------------------------------------------------
# Planner failure handling
# ---------------------------------------------------------

def test_planner_exception_propagates(orchestrator_factory):

    class FailingPlanner:

        def create_plan(self, user_request, telemetry=None):
            raise RuntimeError("Planning failed.")

    planner = FailingPlanner()
    agent = FakeAgent([])

    orchestrator = orchestrator_factory(planner, agent)

    with pytest.raises(RuntimeError, match="Planning failed."):
        orchestrator.run("Inspect my repository.")


def test_telemetry_is_finalized_when_planner_fails(monkeypatch, 
                                                   orchestrator_factory):
    from src.agent import orchestrator as orchestrator_module

    original_telemetry = orchestrator_module.ExecutionTelemetry
    telemetry_instances = []

    class TrackingTelemetry(original_telemetry):

        def __init__(self):
            super().__init__()
            self.finish_called = False
            telemetry_instances.append(self)

        def finish(self):
            self.finish_called = True
            super().finish()

    monkeypatch.setattr(
        orchestrator_module,
        "ExecutionTelemetry",
        TrackingTelemetry,
    )

    class FailingPlanner:

        def create_plan(self, user_request, telemetry=None):
            raise RuntimeError("Planning failed.")

    orchestrator = orchestrator_factory(
        planner=FailingPlanner(),
        agent=FakeAgent([]),
    )

    with pytest.raises(RuntimeError, match="Planning failed."):
        orchestrator.run("Inspect my repository.")

    assert len(telemetry_instances) == 1
    assert telemetry_instances[0].finish_called is True


# ---------------------------------------------------------
# Prompt construction and context preservation
# ---------------------------------------------------------

def test_original_user_request_is_preserved_in_every_step_prompt(orchestrator_factory):
    original_request = (
        "Inventory the workspace and report the exact number "
        "of files, subdirectories, and total directories."
    )

    planner = FakePlanner(create_plan())

    agent = FakeAgent([
        "Workspace inspected.",
        "Tests identified.",
        "Dependencies inspected.",
    ])

    orchestrator = orchestrator_factory(planner, agent)

    orchestrator.run(original_request)

    assert len(agent.calls) == 3

    for call in agent.calls:
        prompt = call["user_input"]

        assert original_request in prompt
        assert "authoritative" in prompt
        assert "explicitly requested deliverable" in prompt


def test_previous_agent_response_is_preserved_for_later_steps(orchestrator_factory):
    planner = FakePlanner(create_plan())

    first_response = (
        "The workspace contains 6 files and 5 subdirectories."
    )

    agent = FakeAgent([
        first_response,
        "Tests identified.",
        "Dependencies inspected.",
    ])

    orchestrator = orchestrator_factory(planner, agent)

    orchestrator.run("Inspect my repository.")

    second_prompt = agent.calls[1]["user_input"]

    assert first_response in second_prompt


def test_previous_agent_response_is_not_duplicated_in_prompt(orchestrator_factory):
    planner = FakePlanner(create_plan())

    first_response = (
        "The workspace contains 6 files and 5 subdirectories."
    )

    agent = FakeAgent([
        first_response,
        "Tests identified.",
        "Dependencies inspected.",
    ])

    orchestrator = orchestrator_factory(planner, agent)

    orchestrator.run("Inspect my repository.")

    second_prompt = agent.calls[1]["user_input"]

    assert second_prompt.count(first_response) == 1


def test_step_prompt_distinguishes_completeness_from_verification(orchestrator_factory):
    planner = FakePlanner(create_plan())

    agent = FakeAgent([
        "Repository inspected.",
        "Tests identified.",
        "Dependencies inspected.",
    ])

    orchestrator = orchestrator_factory(planner, agent)

    orchestrator.run("Inspect my repository.")

    prompt = agent.calls[0]["user_input"].lower()

    assert "independent verification" in prompt
    assert "does not automatically establish" in prompt

def test_orchestrator_marks_file_change_tracking_complete(orchestrator_factory):
    planner = FakePlanner(create_plan())

    file_change = FileChange(
        "src/main.py",
        FileChangeType.CREATED,
    )

    agent = FakeAgent([
        {
            "file_changes": [file_change],
            "agent_response": "Created main.py.",
        },
        "Dependencies inspected.",
    ])

    orchestrator = orchestrator_factory(planner, agent)
    result = orchestrator.run("Create a Python source file.")

    assert result.step_results[0].file_changes == [file_change]
    assert result.step_results[0].file_change_tracking_complete is True

def test_orchestrator_marks_tracking_complete_when_no_file_changes(orchestrator_factory):
    planner = FakePlanner(create_plan())

    agent = FakeAgent([
        "Inspected the repository.",
        "Dependencies inspected.",
        "Task completed.",
    ])

    orchestrator = orchestrator_factory(planner, agent)
    result = orchestrator.run("Inspect the repository.")

    assert all(
        step_result.file_changes == []
        for step_result in result.step_results
    )

    assert all(
        step_result.file_change_tracking_complete is True
        for step_result in result.step_results
    )

def test_orchestrator_marks_tracking_incomplete_after_callback_failure(orchestrator_factory):
    planner = FakePlanner(create_plan())

    first_change = FileChange(
        "src/main.py",
        FileChangeType.CREATED,
    )

    second_change = FileChange(
        "src/utils.py",
        FileChangeType.MODIFIED,
    )

    agent = FakeAgent([
        {
            "file_changes": [
                first_change,
                "invalid file-change event",
                second_change,
            ],
            "agent_response": "Created and modified source files.",
        },
        "Dependencies inspected.",
        "Task completed.",
    ])

    orchestrator = orchestrator_factory(planner, agent)
    result = orchestrator.run("Create and modify source files.")

    first_step = result.step_results[0]

    assert first_step.file_changes == [
        first_change,
        second_change,
    ]

    assert first_step.file_change_tracking_complete is False

    assert len(agent.callback_errors) == 1
    assert isinstance(agent.callback_errors[0], TypeError)


# ---------------------------------------------------------
# Agent-call budget validation
# ---------------------------------------------------------

@pytest.mark.parametrize("budget", [0, -1])
def test_orchestrator_rejects_non_positive_agent_call_budget(budget,
                                                orchestrator_factory):
    with pytest.raises(ValueError):
        orchestrator_factory(
            planner=FakePlanner(create_plan()),
            agent=FakeAgent([]),
            max_agent_calls=budget,
        )


@pytest.mark.parametrize("budget", [True, False, 1.5, "5"])
def test_orchestrator_rejects_non_integer_agent_call_budget(budget, 
                                                        orchestrator_factory):
    with pytest.raises(TypeError):
        orchestrator_factory(
            planner=FakePlanner(create_plan()),
            agent=FakeAgent([]),
            max_agent_calls=budget,
        )
