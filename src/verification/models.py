from dataclasses import dataclass
from enum import Enum 
from pathlib import PurePosixPath 
import math 
from types import MappingProxyType 
from typing import Mapping 
import re 

class FileEntryType(str, Enum):
    FILE = "file"
    SYMLINK = "symlink"

class FingerprintType(str, Enum):
    SHA256 = "sha256"
    HMAC_SHA256 = "hmac_sha256"

class VerificationStatus(str, Enum):
    NOT_VERIFIED = "not_verified"
    VERIFIED = "verified"
    FAILED = "failed"
    INCONCLUSIVE = "inconclusive"

def _validate_relative_path(path: str) -> None:
    #Validate a canonical, workspace-relative posix path 
    if not isinstance(path, str) or not path:
        raise ValueError(
            "relative_path must be a non-empty string. "
        )

    if "\\" in path:
        raise ValueError(
            "relative_path must use POSIX separators. "
        )

    parsed = PurePosixPath(path)

    if (
        parsed.is_absolute() or ".." in parsed.parts 
        or parsed.as_posix() != path or not parsed.parts or 
        re.match(r"^[a-zA-Z]:", path)
    ):
        raise ValueError(
            "relative_path must be a safe canonical relative path. "
        )

@dataclass(frozen=True)
class FileSnapshot:
    relative_path: str 
    entry_type: FileEntryType 
    fingerprint: str | None = None 
    fingerprint_type: FingerprintType | None = None 
    link_target: str | None = None 

    def __post_init__(self) -> None:
        _validate_relative_path(self.relative_path)

        if not isinstance(self.entry_type, FileEntryType):
            raise ValueError(
                "entry_type must be a FileEntryType. "
            )

        if self.entry_type == FileEntryType.FILE:
            if not isinstance(self.fingerprint, str):
                raise ValueError(
                    "Regular files require a fingerprint. "
                )

            if not re.fullmatch(r"[0-9a-f]{64}", self.fingerprint):
                raise ValueError(
                    "fingerprint must be a 64-character lowercase hex digest. "
                )

            if not isinstance(self.fingerprint_type, FingerprintType):
                raise ValueError(
                    "Regular files require a fingerprint_type. "
                )

            if self.link_target is not None:
                raise ValueError(
                    "Regular files caannot have a link target. "
                )

        elif self.entry_type == FileEntryType.SYMLINK:
            if self.fingerprint is not None or self.fingerprint_type is not None:
                raise ValueError(
                    "Symlinks cannot have content fingerprints. "
                )

            if not isinstance(self.link_target, str) or not self.link_target:
                raise ValueError(
                    "Symlinks require a non-empty link_target. "
                )


@dataclass(frozen=True)
class WorkspaceSnapshot:
    entries: Mapping[str, FileSnapshot]
    complete: bool 
    errors: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.entries, Mapping):
            raise ValueError(
                "entries must be a mapping. "
            )

        if not isinstance(self.complete, bool):
            raise ValueError(
                "complete must be a boolean. "
            )

        copied_entries = dict(self.entries)

        for path, entry in copied_entries.items():
            _validate_relative_path(path)

            if not isinstance(entry, FileSnapshot):
                raise ValueError(
                    "Every entry must be a FileSnapshot. "
                )

            if path != entry.relative_path:
                raise ValueError(
                    "Mapping key must match the entry's relative path. "
                )

        if not isinstance(self.errors, (tuple, list)):
            raise ValueError(
                "errors must be a tuple or list. "
            )

        copied_errors = tuple(self.errors)

        if any(not isinstance(error, str) or not error for error in copied_errors):
            raise ValueError(
                "Every error must be a non-empty string. "
            )

        if self.complete and copied_errors:
            raise ValueError(
                "A complete snapshot cannot contain inspection errors. "
            )

        if not self.complete and not copied_errors:
            raise ValueError(
                "An incomplete snapshot must contain atleast one error. "
            )

        object.__setattr__(
            self, 
            "entries",
            MappingProxyType(copied_entries)
        )

        object.__setattr__(
            self,
            "errors",
            copied_errors
        )

@dataclass(frozen=True)
class WorkspaceDiff:
    created: tuple[str, ...] = ()
    modified: tuple[str, ...] = ()
    deleted: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        groups = {
            "created": self.created,
            "modified": self.modified,
            "deleted": self.deleted
        }

        validated_groups = {}

        for name, paths in groups.items():
            if not isinstance(paths, (tuple, list)):
                raise ValueError(
                    f"{name} must be a tuple or list. "
                )

            copied_paths = tuple(paths)

            for path in copied_paths:
                _validate_relative_path(path)

            if len(copied_paths) != len(set(copied_paths)):
                raise ValueError(
                    f"{name} cannot contain duplicate paths. "
                )

            validated_groups[name] = copied_paths 

        all_paths = (
            validated_groups["created"]
            + validated_groups["modified"]
            + validated_groups["deleted"]
        )

        if len(all_paths) != len(set(all_paths)):
            raise ValueError(
                "A path cannot appear in multiple change categories. "
            )

        for name, paths in validated_groups.items():
            object.__setattr__(self, name, paths)

@dataclass(frozen=True)
class TestExecutionResult:
    __test__ = False 
    
    command: tuple[str, ...]
    exit_code: int | None
    stdout: str 
    stderr: str 
    duration_seconds: float 
    timed_out: bool = False 

    def __post_init__(self) -> None:
        if not isinstance(self.command, (tuple, list)):
            raise TypeError(
                "command must be a tuple or list. "
            )

        copied_command = tuple(self.command)

        if not copied_command:
            raise ValueError(
                "command cannot be empty. "
            )

        if any(
            not isinstance(argument, str) or not argument
            for argument in copied_command
        ):
            raise ValueError(
                "Every command must be a non-empty string. "
            )

        object.__setattr__(self, "command", copied_command)

        if (
            self.exit_code is not None 
            and (
                isinstance(self.exit_code, bool)
                or not isinstance(self.exit_code, int)
            )
        ):
            raise TypeError(
                "exit_code must be an integer or None. "
            )

        if not isinstance(self.stdout, str):
            raise TypeError(
                "stdout must be a string. "
            )

        if not isinstance(self.stderr, str):
            raise TypeError(
                "stderr must be a string. "
            )

        if (
            isinstance(self.duration_seconds, bool)
            or not isinstance(self.duration_seconds, (int, float))
        ):
            raise TypeError(
                "duration_seconds must be a number. "
            )

        if (
            not math.isfinite(self.duration_seconds) 
            or self.duration_seconds < 0
        ):
            raise ValueError(
                "duration_seconds must be finite and non-negative. "
            )

        if not isinstance(self.timed_out, bool):
            raise TypeError(
                "timed_out must be a boolean. "
            )


@dataclass(frozen=True)
class VerificationResult:
    status: VerificationStatus
    required: bool 
    reason: str 
    diff: WorkspaceDiff | None = None 
    message: str = ""
    errors: tuple[str, ...] = ()
    execution: TestExecutionResult | None = None 

    def __post_init__(self) -> None:
        if not isinstance(self.status, VerificationStatus):
            raise TypeError(
                "status must be of type VerificationStatus. "
            )

        if not isinstance(self.required, bool):
            raise TypeError(
                "required must be of type boolean. "
            )

        if not isinstance(self.reason, str) or not self.reason.strip():
            raise TypeError(
                "reason must be of type string. "
            )

        if self.diff is not None and not isinstance(self.diff, WorkspaceDiff):
            raise TypeError(
                "diff must be of type WorkspaceDiff. "
            )

        if not isinstance(self.message, str):
            raise TypeError(
                "message must be of type string. "
            )

        if (
            self.execution is not None 
            and not isinstance(self.execution, TestExecutionResult)
        ):
                raise TypeError(
                    "execution must be a TestExecutionResult or None. "
                )

        if not isinstance(self.errors, (tuple, list)):
            raise TypeError(
                "errors must be a tuple or a list. "
            )

        copied_errors = tuple(self.errors)

        if any(
            not isinstance(error, str) or not error.strip()
            for error in copied_errors
        ):
            raise ValueError(
                "Every error must be a non-empty string. "
            )

        object.__setattr__(self, "errors", copied_errors)