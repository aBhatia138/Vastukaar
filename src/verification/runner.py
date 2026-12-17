import math 
from pathlib import Path 
import subprocess
import sys 
import time 

from src.verification.models import TestExecutionResult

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