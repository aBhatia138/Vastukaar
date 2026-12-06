from dataclasses import dataclass, field
from pathlib import PurePosixPath
from enum import Enum 

class ExecutionStatus(str, Enum):
    # NOT_ATTEMPTED = "not_attempted"
    SUCCEEDED = "succeeded"
    PARTIAL = "partial"
    FAILED = "failed"
    UNKNOWN = "unknown"

class VerificationStatus(str, Enum):
    NOT_VERIFIED = "not_verified"
    VERIFIED = "verified"
    FAILED = "failed"
    INCONCLUSIVE = "inconclusive"

class FileChangeType(str, Enum):
    CREATED = "created"
    MODIFIED = "modified"

@dataclass(frozen=True)
class FileChange:
    relative_path: str 
    change_type: FileChangeType 

    def __post_init__(self):
        if (not isinstance(self.relative_path, str) or 
            not self.relative_path.strip()):
            raise ValueError(
                "relative_path must be a non-empty string. "
            )

        if "\\" in self.relative_path:
            raise ValueError(
                "relative_path must use forward slashes. "
            )

        path = PurePosixPath(self.relative_path)

        if path.is_absolute() or ".." in path.parts:
            raise ValueError(
                "relative_path must be a safe relative path. "
            )

        if not isinstance(self.change_type, FileChangeType):
            raise TypeError(
                "change_type must be a FileChangeType. "
            )


@dataclass(frozen=True)
class EvidenceRecord:
    source: str 
    description: str 
    value: str 
    reference: str | None = None 

    def __post_init__(self):
        if not isinstance(self.source, str) or not self.source.strip():
            raise ValueError(
                "Evidence source must be a non-empty string. "
            )

        if not isinstance(self.description, str) or not self.description.strip():
            raise ValueError(
                "Evidence must be a non-empty string. "
            )

        if not isinstance(self.value, str) or not self.value.strip():
            raise ValueError(
                "Evidence value must be a non-empty string. "
            )

        if self.reference is not None:
            if not isinstance(self.reference, str) or not self.reference.strip():
                raise ValueError(
                    "Evidence reference must be a non-empty string. "
                )

@dataclass
class StepResult:
    step_id: int 
    attempt_number: int 
    execution_status: ExecutionStatus = ExecutionStatus.UNKNOWN
    verification_status: VerificationStatus = VerificationStatus.NOT_VERIFIED
    agent_response: str | None = None 
    message: str = ""
    error: str | None = None 
    evidence: list[EvidenceRecord] = field(default_factory=list)
    file_changes: list[FileChange] = field(default_factory=list)
    file_change_tracking_complete: bool = True 

    def __post_init__(self):
        if not isinstance(self.step_id, int) or isinstance(self.step_id, bool):
            raise TypeError(
                "step_id must be an integer. "
            )

        if self.step_id < 1:
            raise ValueError(
                "step_id must be atleast 1. "
            )

        if (not isinstance(self.attempt_number, int) or 
                isinstance(self.attempt_number, bool)):
            raise TypeError(
                "attempt_number must be an integer. "
            )
        
        if self.attempt_number < 1:
            raise ValueError(
                "attempt_number must be atleast 1. "
            )

        if not isinstance(self.execution_status, ExecutionStatus):
            raise TypeError(
                "execution_status must be an ExecutionStatus. "
            )

        if not isinstance(self.verification_status, VerificationStatus):
            raise TypeError(
                "verification_status must be a VerificationStatus. "
            )

        if self.agent_response is not None:
            if not isinstance(self.agent_response, str):
                raise TypeError(
                    "agent_response must be a string or None. "
                )

        if not isinstance(self.message, str):
            raise TypeError(
                "message must be a string. "
            )

        if self.error is not None and not isinstance(self.error, str):
            raise TypeError(
                "error must be a string or None. "
            )

        if not isinstance(self.evidence, list):
            raise TypeError(
                "evidence must be a list. "
            )

        if not all(isinstance(record, EvidenceRecord) 
                    for record in self.evidence):
            raise TypeError(
                "Every evidence item must be an EvidenceRecord. "
            )

        if not isinstance(self.file_changes, list):
            raise TypeError(
                "file_changes must be a list. "
            )

        if not all(isinstance(change, FileChange) for change in self.file_changes):
            raise TypeError(
                "All file_changes must be FileChange instances. "
            )

        if not isinstance(self.file_change_tracking_complete, bool):
            raise TypeError(
                "file_change_tracking_complete must be a boolean. "
            )

        # if self.execution_status == ExecutionStatus.NOT_ATTEMPTED:
        #     if self.verification_status != VerificationStatus.NOT_VERIFIED:
        #         raise ValueError(
        #             "an unattempted step cannot have a verification outcome. "
        #         )

    # @property
    # def attempted(self) -> bool:
    #     return self.execution_status != ExecutionStatus.NOT_ATTEMPTED

    @property
    def verified(self) -> bool:
        return self.verification_status == VerificationStatus.VERIFIED

