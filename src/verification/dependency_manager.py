
import math
import subprocess
import sys
import tempfile
import time
import venv

from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from shutil import rmtree

from src.verification.project import (
    DependencyInspection,
    DependencyStatus,
)


class DependencyPreperationStatus(str, Enum):
    READY = "ready"
    FAILED = "failed"


@dataclass(frozen=True)
class DependencyPreperationResult:
    status: DependencyPreperationStatus
    environment_path: Path | None
    python_executable: Path | None
    errors: tuple[str, ...] = ()


class DependencyManager:

    PYTEST_VERSION = "pytest==9.2.0"

    def __init__(
        self,
        timeout_seconds: int | float = 300,
        environment_parent: Path | None = None,
    ) -> None:

        if (
            isinstance(timeout_seconds, bool)
            or not isinstance(timeout_seconds, (int, float))
        ):
            raise TypeError("timeout_seconds must be a number.")

        if not math.isfinite(timeout_seconds) or timeout_seconds <= 0:
            raise ValueError(
                "timeout_seconds must be finite and positive."
            )

        if environment_parent is not None and not isinstance(
            environment_parent, Path
        ):
            raise TypeError(
                "environment_parent must be a pathlib.Path or None."
            )

        self.timeout_seconds = timeout_seconds
        self.environment_parent = environment_parent

    @staticmethod
    def _get_python_executable(environment_path: Path) -> Path:

        if sys.platform == "win32":
            return environment_path / "Scripts" / "python.exe"

        return environment_path / "bin" / "python"

    def _create_environment(self) -> tuple[Path, Path]:

        if self.environment_parent is not None:
            self.environment_parent.mkdir(
                parents=True,
                exist_ok=True,
            )

        environment_path = Path(
            tempfile.mkdtemp(
                prefix="vastukaar-venv-",
                dir=self.environment_parent,
            )
        )

        try:
            venv.EnvBuilder(
                with_pip=True,
                clear=True,
            ).create(environment_path)

            python_executable = self._get_python_executable(
                environment_path
            )

            if not python_executable.is_file():
                raise RuntimeError(
                    "Virtual environment Python executable "
                    "was not created."
                )

            return environment_path, python_executable

        except Exception:
            rmtree(environment_path, ignore_errors=True)
            raise

    def _install_dependencies(
        self,
        python_executable: Path,
        dependencies: tuple[str, ...],
    ) -> None:

        install_dependencies = list(dependencies)

        if not any(
            dependency.split("[", 1)[0].split("==", 1)[0].lower()
            == "pytest"
            for dependency in install_dependencies
        ):
            install_dependencies.append(self.PYTEST_VERSION)

        command = (
            str(python_executable),
            "-m",
            "pip",
            "install",
            "--disable-pip-version-check",
            "--no-input",
            "--only-binary=:all:",
            *install_dependencies,
        )

        subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=self.timeout_seconds,
            shell=False,
            check=True,
        )

    def prepare(
        self,
        inspection: DependencyInspection,
    ) -> DependencyPreperationResult:

        if not isinstance(inspection, DependencyInspection):
            raise TypeError(
                "inspection must be a DependencyInspection instance."
            )

        if inspection.status == DependencyStatus.UNSUPPORTED:
            return DependencyPreperationResult(
                status=DependencyPreperationStatus.FAILED,
                environment_path=None,
                python_executable=None,
                errors=inspection.errors,
            )

        environment_path = None

        try:
            environment_path, python_executable = (
                self._create_environment()
            )

            self._install_dependencies(
                python_executable,
                inspection.dependencies,
            )

            return DependencyPreperationResult(
                status=DependencyPreperationStatus.READY,
                environment_path=environment_path,
                python_executable=python_executable,
            )

        except (
            OSError,
            subprocess.SubprocessError,
            RuntimeError,
        ) as exc:

            if environment_path is not None:
                rmtree(environment_path, ignore_errors=True)

            return DependencyPreperationResult(
                status=DependencyPreperationStatus.FAILED,
                environment_path=None,
                python_executable=None,
                errors=(
                    f"{type(exc).__name__}: {exc}",
                ),
            )

    @staticmethod
    def cleanup(
        result: DependencyPreperationResult,
    ) -> None:

        if not isinstance(result, DependencyPreperationResult):
            raise TypeError(
                "result must be a DependencyPreperationResult instance."
            )

        if result.environment_path is not None:
            rmtree(
                result.environment_path,
                ignore_errors=True,
            )
