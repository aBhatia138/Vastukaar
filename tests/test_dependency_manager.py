import subprocess 
import sys 

import pytest

from pathlib import Path 
from unittest.mock import patch 

from src.verification.dependency_manager import (
    DependencyManager,
    DependencyPreperationStatus,
    DependencyPreperationResult
)

from src.verification.project import (
    DependencyInspection,
    DependencyStatus,
)

def create_fake_environment(manager, tmp_path):
    environment_path = tmp_path / "fake-env"
    environment_path.mkdir()

    python_executable = manager._get_python_executable(environment_path)

    python_executable.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    python_executable.write_text("")

    return environment_path, python_executable

def supported_inspection():
    return DependencyInspection(
        status=DependencyStatus.SUPPORTED,
        dependencies=("requests==2.32.0",),
    )

def test_create_environment(tmp_path):
    manager = DependencyManager(
        environment_parent=tmp_path,
    )

    def fake_create(builder, environment_path):
        environment_path = Path(environment_path)

        python_executable = manager._get_python_executable(
            environment_path
        )

        python_executable.parent.mkdir(
            parents=True,
            exist_ok=True,
        )
        python_executable.write_text("")

    with patch(
        "src.verification.dependency_manager.venv.EnvBuilder.create",
        autospec=True,
        side_effect=fake_create,
    ):
        environment_path, python_executable = (
            manager._create_environment()
        )

    assert environment_path.is_dir()
    assert python_executable.is_file()

    manager.cleanup(
        DependencyPreperationResult(
            status=DependencyPreperationStatus.READY,
            environment_path=environment_path,
            python_executable=python_executable,
        )
    )

def test_create_environment_uses_platform_python_path(tmp_path):
    manager = DependencyManager()

    environment_path = tmp_path / "venv"

    if sys.platform == "win32":
        expected = environment_path / "Scripts" / "python.exe"
    else:
        expected = environment_path / "bin" / "python"

    assert manager._get_python_executable(environment_path) == expected


def test_install_dependencies_builds_expected_command(tmp_path):
    manager = DependencyManager()

    python_executable = tmp_path / "python"

    with patch(
        "src.verification.dependency_manager.subprocess.run"
    ) as run_mock:

        manager._install_dependencies(
            python_executable,
            ("requests==2.32.0",),
        )

    command = run_mock.call_args.args[0]

    assert str(python_executable) in command
    assert "install" in command
    assert "--only-binary=:all:" in command
    assert "requests==2.32.0" in command
    assert "pytest==9.2.0" in command

    assert run_mock.call_args.kwargs["shell"] is False
    assert run_mock.call_args.kwargs["check"] is True


def test_pytest_is_not_duplicated():
    manager = DependencyManager()

    with patch(
        "src.verification.dependency_manager.subprocess.run"
    ) as run_mock:

        manager._install_dependencies(
            Path("python"),
            ("pytest==9.2.0", "requests==2.32.0"),
        )

    command = run_mock.call_args.args[0]

    assert command.count("pytest==9.2.0") == 1


def test_unsupported_dependencies_prevent_environment_creation():
    manager = DependencyManager()

    inspection = DependencyInspection(
        status=DependencyStatus.UNSUPPORTED,
        errors=("Unsupported dependency declaration.",),
    )

    with patch.object(
        manager,
        "_create_environment",
    ) as create_mock:

        result = manager.prepare(inspection)

    create_mock.assert_not_called()

    assert result.status == DependencyPreperationStatus.FAILED
    assert result.environment_path is None
    assert result.python_executable is None
    assert result.errors == inspection.errors


def test_prepare_successfully(tmp_path):
    manager = DependencyManager(
        environment_parent=tmp_path,
    )

    inspection = DependencyInspection(
        status=DependencyStatus.NOT_DECLARED,
    )

    fake_environment = create_fake_environment(
        manager,
        tmp_path,
    )

    with patch.object(
        manager,
        "_create_environment",
        return_value=fake_environment,
    ), patch.object(
        manager,
        "_install_dependencies",
    ):
        result = manager.prepare(inspection)

    assert result.status == DependencyPreperationStatus.READY
    assert result.environment_path.is_dir()
    assert result.python_executable.is_file()

    manager.cleanup(result)

def test_installation_failure_cleans_environment(tmp_path):
    manager = DependencyManager(
        environment_parent=tmp_path,
    )

    fake_environment = create_fake_environment(
        manager,
        tmp_path,
    )

    environment_path, _ = fake_environment

    with patch.object(
        manager,
        "_create_environment",
        return_value=fake_environment,
    ), patch.object(
        manager,
        "_install_dependencies",
        side_effect=subprocess.CalledProcessError(
            1,
            ["pip", "install"],
        ),
    ):
        result = manager.prepare(supported_inspection())

    assert result.status == DependencyPreperationStatus.FAILED
    assert result.environment_path is None
    assert result.python_executable is None
    assert result.errors
    assert not environment_path.exists()

def test_cleanup_removes_environment(tmp_path):
    manager = DependencyManager(
        environment_parent=tmp_path,
    )

    environment_path, python_executable = (
        create_fake_environment(manager, tmp_path)
    )

    result = DependencyPreperationResult(
        status=DependencyPreperationStatus.READY,
        environment_path=environment_path,
        python_executable=python_executable,
    )

    manager.cleanup(result)

    assert not environment_path.exists()

def test_prepare_rejects_invalid_inspection():
    manager = DependencyManager()

    with pytest.raises(TypeError):
        manager.prepare("invalid")


def test_cleanup_rejects_invalid_result():
    with pytest.raises(TypeError):
        DependencyManager.cleanup("invalid")


@pytest.mark.parametrize("timeout", [0, -1, float("inf"), float("nan")])
def test_invalid_timeout(timeout):
    with pytest.raises(ValueError):
        DependencyManager(timeout_seconds=timeout)


def test_boolean_timeout_is_rejected():
    with pytest.raises(TypeError):
        DependencyManager(timeout_seconds=True)
