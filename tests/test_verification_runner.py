import math
from pathlib import Path

import pytest

from src.verification.models import (
    TestExecutionResult,
    VerificationStatus,
    VerificationResult
)

from src.verification.project import (
    DependencyInspection,
    DependencyStatus
)

from src.verification.runner import VerificationRunner

import subprocess 

from unittest.mock import Mock, patch


def test_default_timeout():
    runner = VerificationRunner()

    assert runner.timeout_seconds == 300


@pytest.mark.parametrize(
    "timeout",
    [30, 30.5, 600],
)
def test_valid_timeout(timeout):
    runner = VerificationRunner(timeout_seconds=timeout)

    assert runner.timeout_seconds == timeout


@pytest.mark.parametrize(
    "timeout",
    [True, False, "300", None],
)
def test_invalid_timeout_type(timeout):
    with pytest.raises(TypeError):
        VerificationRunner(timeout_seconds=timeout)


@pytest.mark.parametrize(
    "timeout",
    [0, -1, -0.5, math.inf, -math.inf, math.nan],
)
def test_invalid_timeout_value(timeout):
    with pytest.raises(ValueError):
        VerificationRunner(timeout_seconds=timeout)


def test_resolve_existing_workspace(tmp_path):
    runner = VerificationRunner()

    result = runner._resolve_workspace(tmp_path)

    assert result == tmp_path.resolve()
    assert result.is_absolute()
    assert result.is_dir()


def test_resolve_nonexistent_workspace(tmp_path):
    runner = VerificationRunner()

    with pytest.raises(FileNotFoundError):
        runner._resolve_workspace(tmp_path / "missing")


def test_resolve_file_instead_of_directory(tmp_path):
    runner = VerificationRunner()

    file_path = tmp_path / "example.py"
    file_path.write_text("print('hello')", encoding="utf-8")

    with pytest.raises(NotADirectoryError):
        runner._resolve_workspace(file_path)


def test_resolve_workspace_rejects_string(tmp_path):
    runner = VerificationRunner()

    with pytest.raises(TypeError):
        runner._resolve_workspace(str(tmp_path))

def test_execute_tests_success(tmp_path, monkeypatch):
    runner = VerificationRunner()

    completed = subprocess.CompletedProcess(
        args=["python", "-m", "pytest", "-q"],
        returncode=0,
        stdout="5 passed",
        stderr="",
    )

    mock_run = Mock(return_value=completed)
    monkeypatch.setattr(
        "src.verification.runner.subprocess.run",
        mock_run,
    )

    result = runner.execute_tests(tmp_path)

    assert isinstance(result, TestExecutionResult)
    assert result.exit_code == 0
    assert result.stdout == "5 passed"
    assert result.stderr == ""
    assert result.duration_seconds >= 0
    assert result.timed_out is False

    mock_run.assert_called_once()

    kwargs = mock_run.call_args.kwargs

    assert kwargs["cwd"] == tmp_path.resolve()
    assert kwargs["capture_output"] is True
    assert kwargs["text"] is True
    assert kwargs["shell"] is False
    assert kwargs["check"] is False


def test_execute_tests_failure(tmp_path, monkeypatch):
    runner = VerificationRunner()

    completed = subprocess.CompletedProcess(
        args=["python", "-m", "pytest", "-q"],
        returncode=1,
        stdout="1 failed",
        stderr="",
    )

    monkeypatch.setattr(
        "src.verification.runner.subprocess.run",
        Mock(return_value=completed),
    )

    result = runner.execute_tests(tmp_path)

    assert result.exit_code == 1
    assert result.stdout == "1 failed"
    assert result.timed_out is False


def test_execute_tests_timeout(tmp_path, monkeypatch):
    runner = VerificationRunner(timeout_seconds=1)

    exception = subprocess.TimeoutExpired(
        cmd=["python", "-m", "pytest", "-q"],
        timeout=1,
        output=b"Running tests",
        stderr=b"Timeout occurred",
    )

    monkeypatch.setattr(
        "src.verification.runner.subprocess.run",
        Mock(side_effect=exception),
    )

    result = runner.execute_tests(tmp_path)

    assert result.exit_code is None
    assert result.stdout == "Running tests"
    assert result.stderr == "Timeout occurred"
    assert result.timed_out is True


def test_execute_tests_process_launch_error(tmp_path, monkeypatch):
    runner = VerificationRunner()

    monkeypatch.setattr(
        "src.verification.runner.subprocess.run",
        Mock(side_effect=OSError("Process could not start")),
    )

    result = runner.execute_tests(tmp_path)

    assert result.exit_code is None
    assert result.stdout == ""
    assert "Process could not start" in result.stderr
    assert result.timed_out is False

def create_execution_result(**overrides):
    values = {
        "command": ("python", "-m", "pytest", "-q"),
        "exit_code": 0,
        "stdout": "5 passed",
        "stderr": "",
        "duration_seconds": 1.0,
        "timed_out": False,
    }

    values.update(overrides)

    return TestExecutionResult(**values)


def test_interpret_successful_execution():
    runner = VerificationRunner()

    execution = create_execution_result()

    result = runner.interpret_result(execution)

    assert result.status == VerificationStatus.VERIFIED
    assert result.required is True
    assert result.reason == "tests_passed"
    assert result.execution is execution


def test_interpret_failed_tests():
    runner = VerificationRunner()

    execution = create_execution_result(
        exit_code=1,
        stdout="1 failed",
    )

    result = runner.interpret_result(execution)

    assert result.status == VerificationStatus.FAILED
    assert result.reason == "tests_failed"
    assert result.execution is execution


@pytest.mark.parametrize("exit_code", [2, 3, 4, 6, 10, -1])
def test_interpret_unexpected_exit_codes(exit_code):
    runner = VerificationRunner()

    execution = create_execution_result(
        exit_code=exit_code,
    )

    result = runner.interpret_result(execution)

    assert result.status == VerificationStatus.INCONCLUSIVE
    assert result.reason == "pytest_execution_error"


def test_interpret_no_tests_collected():
    runner = VerificationRunner()

    execution = create_execution_result(
        exit_code=5,
        stdout="no tests ran",
    )

    result = runner.interpret_result(execution)

    assert result.status == VerificationStatus.INCONCLUSIVE
    assert result.reason == "no_tests_collected"


def test_interpret_timeout():
    runner = VerificationRunner()

    execution = create_execution_result(
        exit_code=None,
        timed_out=True,
    )

    result = runner.interpret_result(execution)

    assert result.status == VerificationStatus.INCONCLUSIVE
    assert result.reason == "test_execution_timeout"


def test_interpret_process_launch_failure():
    runner = VerificationRunner()

    execution = create_execution_result(
        exit_code=None,
        stderr="Failed to start pytest.",
    )

    result = runner.interpret_result(execution)

    assert result.status == VerificationStatus.INCONCLUSIVE
    assert result.reason == "test_execution_failed"


def test_interpret_rejects_invalid_execution():
    runner = VerificationRunner()

    with pytest.raises(TypeError):
        runner.interpret_result("invalid")

def test_supported_dependencies_allow_test_execution(tmp_path):
    runner = VerificationRunner()

    execution = create_execution_result(exit_code=0)

    with patch(
        "src.verification.runner.ProjectDetector.inspect_dependencies",
            return_value=DependencyInspection(
                status=DependencyStatus.SUPPORTED,
                dependencies=("pytest==9.2.0",),
            ),
        ), patch.object(
            runner,
            "execute_tests",
            return_value=execution,
    ) as execute_mock:
        result = runner.run(tmp_path)

    execute_mock.assert_called_once_with(tmp_path)

    assert result.status == VerificationStatus.VERIFIED
    assert result.reason == "tests_passed"
    assert result.execution == execution 

def test_no_declared_dependencies_allow_test_execution(tmp_path):
    runner = VerificationRunner()

    execution = create_execution_result(exit_code=0)

    with patch(
        "src.verification.runner.ProjectDetector.inspect_dependencies",
        return_value=DependencyInspection(
            status=DependencyStatus.NOT_DECLARED,
        ),
    ), patch.object(
        runner,
        "execute_tests",
        return_value=execution,
    ) as execute_mock:

        result = runner.run(tmp_path)

    execute_mock.assert_called_once_with(tmp_path)

    assert result.status == VerificationStatus.VERIFIED
    assert result.execution == execution


def test_unsupported_dependencies_prevent_test_execution(tmp_path):
    runner = VerificationRunner()

    with patch(
        "src.verification.runner.ProjectDetector.inspect_dependencies",
        return_value=DependencyInspection(
            status=DependencyStatus.UNSUPPORTED,
            errors=("Git dependencies are not supported.",),
        ),
    ), patch.object(
        runner,
        "execute_tests",
    ) as execute_mock:

        result = runner.run(tmp_path)

    execute_mock.assert_not_called()

    assert result.status == VerificationStatus.INCONCLUSIVE
    assert result.required is True
    assert result.reason == "unsupported_dependencies"
    assert result.execution is None
    assert result.errors == ("Git dependencies are not supported.",)


def test_project_inspection_error_prevents_test_execution(tmp_path):
    runner = VerificationRunner()

    with patch(
        "src.verification.runner.ProjectDetector.inspect_dependencies",
        side_effect=OSError("Cannot read project configuration."),
    ), patch.object(
        runner,
        "execute_tests",
    ) as execute_mock:

        result = runner.run(tmp_path)

    execute_mock.assert_not_called()

    assert result.status == VerificationStatus.INCONCLUSIVE
    assert result.required is True
    assert result.reason == "project_inspection_failed"
    assert result.execution is None
    assert "OSError" in result.errors[0]