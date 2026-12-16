import math
from pathlib import Path

import pytest

from src.verification.runner import VerificationRunner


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