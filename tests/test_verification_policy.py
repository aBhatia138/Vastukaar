import pytest 

from src.agent.orchestrator import Orchestrator
from src.verification.models import WorkspaceDiff 

@pytest.mark.parametrize(
    "diff",
    [
        pytest.param(
            WorkspaceDiff(created=("src/new_module.py",)),
            id="python-file-created",
        ),
        pytest.param(
            WorkspaceDiff(modified=("src/main.py",)),
            id="python-file-modified",
        ),
        pytest.param(
            WorkspaceDiff(deleted=("src/old_module.py",)),
            id="python-file-deleted",
        ),
        pytest.param(
            WorkspaceDiff(modified=("src/main.PY",)),
            id="uppercase-python-extension",
        ),
        pytest.param(
            WorkspaceDiff(
                created=("src/new_module.py",),
                modified=("README.md",),
            ),
            id="mixed-python-and-non-python-changes",
        ),
    ],
)
def test_requires_verification_when_python_source_changes(diff):
    assert Orchestrator._requires_verification(diff) is True


@pytest.mark.parametrize(
    "diff",
    [
        pytest.param(
            WorkspaceDiff(modified=("README.md",)),
            id="markdown-changed",
        ),
        pytest.param(
            WorkspaceDiff(modified=("pyproject.toml",)),
            id="toml-changed",
        ),
        pytest.param(
            WorkspaceDiff(
                created=("README.md",),
                modified=("docs/architecture.md",),
                deleted=("config/settings.toml",),
            ),
            id="multiple-non-python-changes",
        ),
        pytest.param(
            WorkspaceDiff(),
            id="empty-diff",
        ),
    ],
)
def test_does_not_require_verification_when_python_source_is_unchanged(diff):
    assert Orchestrator._requires_verification(diff) is False