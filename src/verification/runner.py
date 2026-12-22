import math 
from pathlib import Path 
import subprocess
import sys 
import time 

from src.verification.models import (
    TestExecutionResult,
    VerificationResult,
    VerificationStatus,
)

from src.verification.project import (
    ProjectDetector,
    DependencyStatus
)

class VerificationRunner:

    def __init__(self, timeout_seconds: int | float = 300) -> None:

        if (isinstance(timeout_seconds, bool) 
            or not isinstance(timeout_seconds,(int, float))):
            raise TypeError(
                "timeout_seconds must be a number. "
            )

        if (not math.isfinite(timeout_seconds) or timeout_seconds <= 0):
            raise ValueError(
                "timeout_seconds must be finite and positive. "
            )

        self.timeout_seconds = timeout_seconds

    @staticmethod
    def _resolve_workspace(workspace_root: Path) -> Path:
        if not isinstance(workspace_root, Path):
            raise TypeError(
                "workspace_root must be a pathlib.Path "
            )

        resolved_root = workspace_root.resolve(strict=True)

        if not resolved_root.is_dir():
            raise NotADirectoryError(
                "workspace_root must be a directory. "
            )

        return resolved_root

    @staticmethod
    def _decode_output(output: str | bytes | None) -> str:
        if output is None:
            return ""

        if isinstance(output, bytes):
            return output.decode("utf-8", errors="replace")

        return output 

    def execute_tests(
            self,
            workspace_root: Path
    ) -> TestExecutionResult:
        resolved_root = self._resolve_workspace(workspace_root)

        command = (
            sys.executable,
            "-m",
            "pytest",
            "-q",
        )

        start_time = time.monotonic()

        try:
            completed = subprocess.run(
                list(command),
                cwd=resolved_root,
                capture_output=True,
                text=True,
                timeout=self.timeout_seconds,
                shell=False,
                check=False,
            )

            duration = time.monotonic() - start_time 

            return TestExecutionResult(
                command=command,
                exit_code=completed.returncode,
                stdout=completed.stdout,
                stderr=completed.stderr,
                duration_seconds=duration,
            )

        except subprocess.TimeoutExpired as e:
            duration = time.monotonic() - start_time 

            return TestExecutionResult(
                command=command,
                exit_code=None,
                stdout=self._decode_output(e.stdout),
                stderr=self._decode_output(e.stderr),
                duration_seconds=duration,
                timed_out=True,
            )

        except OSError as e:
            duration = time.monotonic() - start_time

            return TestExecutionResult(
                command=command,
                exit_code=None,
                stdout="",
                stderr=(
                    f"Failed to start pytest: "
                    f"{type(e).__name__}: {e}"
                ),
                duration_seconds=duration
            )

    def interpret_result(
            self,
            execution: TestExecutionResult
    ) -> VerificationResult:
        if not isinstance(execution, TestExecutionResult):
            raise TypeError(
                "execution object must be of type TestExecutionResult. "
            )

        if execution.timed_out:
            return VerificationResult(
                status=VerificationStatus.INCONCLUSIVE,
                required=True,
                reason="test_execution_timeout",
                message=(
                    "Pytest exceeded the configured execution timeout. "
                ),
                execution=execution 
            )

        if execution.exit_code is None:
            return VerificationResult(
                status=VerificationStatus.INCONCLUSIVE,
                required=True,
                reason="test_execution_failed",
                message=(
                    "Pytest could not be executed successfully. "
                ),
                execution=execution,
            )

        if execution.exit_code == 0:
            return VerificationResult(
                status=VerificationStatus.VERIFIED,
                required=True,
                reason="tests_passed",
                message="All collected tests passed. ",
                execution=execution,
            )

        if execution.exit_code == 1:
            return VerificationResult(
                status=VerificationStatus.FAILED,
                required=True,
                reason="tests_failed",
                message="One or more tests failed.",
                execution=execution,
            )

        if execution.exit_code == 5:
            return VerificationResult(
                status=VerificationStatus.INCONCLUSIVE,
                required=True,
                reason="no_tests_collected",
                message="Pytest did not collect any tests.",
                execution=execution,
            )

        return VerificationResult(
            status=VerificationStatus.INCONCLUSIVE,
            required=True,
            reason="pytest_execution_error",
            message=(
                f"Pytest exited with unexpected or non-test "
                f"error code {execution.exit_code}."
            ),
            execution=execution,
        )

    def run(self, workspace_root: Path) -> VerificationResult:

        #Inspect the project before executing tests 
        try:
            inspection = ProjectDetector(
                workspace_root
            ).inspect_dependencies()

        except Exception as e:
            return VerificationResult(
                status=VerificationStatus.INCONCLUSIVE,
                required=True,
                reason="project_inspection_failed",
                message="Could not inspect project configuration. Tests were not executed. ",
                errors=(f"{type(e).__name__}: {e}",),
            )

        #Do not execute tests when dependency declarations 
        #violate the supported dependency policy

        if inspection.status == DependencyStatus.UNSUPPORTED:
            return VerificationResult(
                status=VerificationStatus.INCONCLUSIVE,
                required=True,
                reason="unsupported_dependencies",
                message=(
                    "Dependency declarations are unsupported. "
                    "Tests were not executed. "
                ),
                errors=inspection.errors,
            )

        #Supported or undeclared dependencies:
        #continue using the existing environment 
        execution = self.execute_tests(workspace_root)

        return self.interpret_result(execution)
