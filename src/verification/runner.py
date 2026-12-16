import math 
from pathlib import Path 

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