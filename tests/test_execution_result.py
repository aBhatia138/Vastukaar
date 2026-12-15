import math
import pytest

from src.verification.models import (
    TestExecutionResult,
    VerificationResult,
    VerificationStatus,
)


def create_execution(**overrides):
    values = {
        "command": ("python", "-m", "pytest", "-q"),
        "exit_code": 0,
        "stdout": "5 passed",
        "stderr": "",
        "duration_seconds": 1.25,
        "timed_out": False,
    }

    values.update(overrides)

    return TestExecutionResult(**values)


def test_valid_execution_result():
    result = create_execution()

    assert result.command == ("python", "-m", "pytest", "-q")
    assert result.exit_code == 0
    assert result.stdout == "5 passed"
    assert result.stderr == ""
    assert result.duration_seconds == 1.25
    assert result.timed_out is False


def test_command_list_is_converted_to_tuple():
    result = create_execution(
        command=["python", "-m", "pytest"]
    )

    assert result.command == ("python", "-m", "pytest")
    assert isinstance(result.command, tuple)


@pytest.mark.parametrize(
    "command",
    [
        (),
        ("python", ""),
        ("python", 123),
        None,
    ],
)
def test_invalid_command(command):
    with pytest.raises((TypeError, ValueError)):
        create_execution(command=command)


@pytest.mark.parametrize(
    "exit_code",
    [
        True,
        False,
        1.5,
        "0",
    ],
)
def test_invalid_exit_code(exit_code):
    with pytest.raises(TypeError):
        create_execution(exit_code=exit_code)


@pytest.mark.parametrize(
    "duration",
    [
        -1,
        math.inf,
        -math.inf,
        math.nan,
    ],
)
def test_invalid_duration(duration):
    with pytest.raises(ValueError):
        create_execution(duration_seconds=duration)


def test_boolean_duration_is_rejected():
    with pytest.raises(TypeError):
        create_execution(duration_seconds=True)


def test_negative_exit_code_is_allowed():
    result = create_execution(exit_code=-1)

    assert result.exit_code == -1


def test_timed_out_execution():
    result = create_execution(
        exit_code=None,
        timed_out=True,
    )

    assert result.timed_out is True
    assert result.exit_code is None


def test_verification_result_accepts_execution():
    execution = create_execution()

    result = VerificationResult(
        status=VerificationStatus.VERIFIED,
        required=True,
        reason="tests_passed",
        execution=execution,
    )

    assert result.execution is execution


def test_verification_result_rejects_invalid_execution():
    with pytest.raises(TypeError):
        VerificationResult(
            status=VerificationStatus.VERIFIED,
            required=True,
            reason="tests_passed",
            execution="invalid",
        )


def test_verification_result_without_execution():
    result = VerificationResult(
        status=VerificationStatus.NOT_VERIFIED,
        required=True,
        reason="pending",
    )

    assert result.execution is None