
import pytest
from dataclasses import FrozenInstanceError

from src.agent.results import (
    ExecutionStatus,
    VerificationStatus,
    EvidenceRecord,
    StepResult
)


# ============================================================
# EvidenceRecord tests
# ============================================================

class TestEvidenceRecord:

    def test_valid_evidence_record(self):
        evidence = EvidenceRecord(
            source="test_execution",
            description="Configuration validation tests",
            value="3 tests passed, 0 failed",
            reference="test_run_001"
        )

        assert evidence.source == "test_execution"
        assert evidence.description == "Configuration validation tests"
        assert evidence.value == "3 tests passed, 0 failed"
        assert evidence.reference == "test_run_001"

    def test_reference_can_be_none(self):
        evidence = EvidenceRecord(
            source="file_inspection",
            description="Inspected config.py",
            value="Validation logic found",
            reference=None
        )

        assert evidence.reference is None

    @pytest.mark.parametrize(
        "field_name, field_value",
        [
            ("source", ""),
            ("source", "   "),
            ("description", ""),
            ("description", "   "),
            ("value", ""),
            ("value", "   ")
        ]
    )
    def test_required_string_fields_cannot_be_empty(
        self,
        field_name,
        field_value
    ):
        values = {
            "source": "test_execution",
            "description": "Configuration validation tests",
            "value": "3 tests passed"
        }

        values[field_name] = field_value

        with pytest.raises(ValueError):
            EvidenceRecord(**values)

    def test_invalid_reference_type(self):
        with pytest.raises(ValueError):
            EvidenceRecord(
                source="test_execution",
                description="Configuration tests",
                value="3 tests passed",
                reference=123
            )

    def test_empty_reference_is_rejected(self):
        with pytest.raises(ValueError):
            EvidenceRecord(
                source="test_execution",
                description="Configuration tests",
                value="3 tests passed",
                reference="   "
            )

    def test_evidence_record_is_immutable(self):
        evidence = EvidenceRecord(
            source="test_execution",
            description="Configuration tests",
            value="3 tests passed"
        )

        with pytest.raises(FrozenInstanceError):
            evidence.value = "10 tests passed"


# ============================================================
# StepResult construction and validation tests
# ============================================================

class TestStepResult:

    def test_valid_step_result(self):
        result = StepResult(
            step_id=1,
            attempt_number=1,
            execution_status=ExecutionStatus.SUCCEEDED,
            verification_status=VerificationStatus.NOT_VERIFIED,
            agent_response="Implemented input validation.",
            message="Implementation completed."
        )

        assert result.step_id == 1
        assert result.attempt_number == 1
        assert result.execution_status == ExecutionStatus.SUCCEEDED
        assert result.verification_status == VerificationStatus.NOT_VERIFIED
        assert result.agent_response == "Implemented input validation."
        assert result.message == "Implementation completed."
        assert result.error is None
        assert result.evidence == []

    def test_default_values(self):
        result = StepResult(
            step_id=1,
            attempt_number=1
        )

        assert result.execution_status == ExecutionStatus.UNKNOWN
        assert result.verification_status == VerificationStatus.NOT_VERIFIED
        assert result.agent_response is None
        assert result.message == ""
        assert result.error is None
        assert result.evidence == []

    @pytest.mark.parametrize(
        "step_id",
        [0, -1]
    )
    def test_invalid_step_id_value(self, step_id):
        with pytest.raises(ValueError):
            StepResult(
                step_id=step_id,
                attempt_number=1
            )

    @pytest.mark.parametrize(
        "step_id",
        ["1", 1.5, True, None]
    )
    def test_invalid_step_id_type(self, step_id):
        with pytest.raises(TypeError):
            StepResult(
                step_id=step_id,
                attempt_number=1
            )

    @pytest.mark.parametrize(
        "attempt_number",
        [0, -1]
    )
    def test_invalid_attempt_number_value(self, attempt_number):
        with pytest.raises(ValueError):
            StepResult(
                step_id=1,
                attempt_number=attempt_number
            )

    @pytest.mark.parametrize(
        "attempt_number",
        ["1", 1.5, True, None]
    )
    def test_invalid_attempt_number_type(self, attempt_number):
        with pytest.raises(TypeError):
            StepResult(
                step_id=1,
                attempt_number=attempt_number
            )

    def test_invalid_execution_status(self):
        with pytest.raises(TypeError):
            StepResult(
                step_id=1,
                attempt_number=1,
                execution_status="succeeded"
            )

    def test_invalid_verification_status(self):
        with pytest.raises(TypeError):
            StepResult(
                step_id=1,
                attempt_number=1,
                verification_status="verified"
            )

    def test_invalid_agent_response_type(self):
        with pytest.raises(TypeError):
            StepResult(
                step_id=1,
                attempt_number=1,
                agent_response=123
            )

    def test_invalid_message_type(self):
        with pytest.raises(TypeError):
            StepResult(
                step_id=1,
                attempt_number=1,
                message=123
            )

    def test_invalid_error_type(self):
        with pytest.raises(TypeError):
            StepResult(
                step_id=1,
                attempt_number=1,
                error=123
            )

    def test_evidence_must_be_a_list(self):
        with pytest.raises(TypeError):
            StepResult(
                step_id=1,
                attempt_number=1,
                evidence="not a list"
            )

    def test_evidence_items_must_be_evidence_records(self):
        with pytest.raises(TypeError):
            StepResult(
                step_id=1,
                attempt_number=1,
                evidence=["not an evidence record"]
            )

    def test_valid_evidence_list(self):
        evidence = EvidenceRecord(
            source="test_execution",
            description="Configuration tests",
            value="3 tests passed"
        )

        result = StepResult(
            step_id=1,
            attempt_number=1,
            execution_status=ExecutionStatus.SUCCEEDED,
            verification_status=VerificationStatus.VERIFIED,
            evidence=[evidence]
        )

        assert len(result.evidence) == 1
        assert result.evidence[0] is evidence


# ============================================================
# Derived property tests
# ============================================================

class TestStepResultProperties:

    @pytest.mark.parametrize(
        "verification_status, expected",
        [
            (VerificationStatus.NOT_VERIFIED, False),
            (VerificationStatus.VERIFIED, True),
            (VerificationStatus.FAILED, False),
            (VerificationStatus.INCONCLUSIVE, False)
        ]
    )

    def test_verified_property(self, verification_status, expected):
        result = StepResult(
            step_id=1,
            attempt_number=1,
            execution_status=ExecutionStatus.SUCCEEDED,
            verification_status=verification_status
        )

        assert result.verified is expected


# ============================================================
# Cross-field invariant tests
# ============================================================

class TestStepResultInvariants:

    def test_execution_can_succeed_while_verification_fails(self):
        result = StepResult(
            step_id=1,
            attempt_number=1,
            execution_status=ExecutionStatus.SUCCEEDED,
            verification_status=VerificationStatus.FAILED,
            message="File modification succeeded, but tests failed."
        )

        assert result.verified is False
        assert result.execution_status == ExecutionStatus.SUCCEEDED

    def test_execution_can_succeed_with_inconclusive_verification(self):
        result = StepResult(
            step_id=1,
            attempt_number=1,
            execution_status=ExecutionStatus.SUCCEEDED,
            verification_status=VerificationStatus.INCONCLUSIVE
        )

        assert result.execution_status == ExecutionStatus.SUCCEEDED
        assert result.verified is False

    def test_multiple_attempts_are_distinguishable(self):
        first_attempt = StepResult(
            step_id=2,
            attempt_number=1,
            execution_status=ExecutionStatus.SUCCEEDED,
            verification_status=VerificationStatus.FAILED
        )

        second_attempt = StepResult(
            step_id=2,
            attempt_number=2,
            execution_status=ExecutionStatus.SUCCEEDED,
            verification_status=VerificationStatus.VERIFIED
        )

        assert first_attempt.step_id == second_attempt.step_id
        assert first_attempt.attempt_number != second_attempt.attempt_number
        assert first_attempt.verified is False
        assert second_attempt.verified is True

def test_step_result_file_change_tracking_complete_defaults_to_true():
    result = StepResult(
        step_id=1,
        attempt_number=1,
    )

    assert result.file_change_tracking_complete is True 

@pytest.mark.parametrize("value", [True, False])
def test_step_result_accepts_boolean_file_change_tracking_status(value):
    result = StepResult(
        step_id=1,
        attempt_number=1,
        file_change_tracking_complete=value,
    )

    assert result.file_change_tracking_complete is value


@pytest.mark.parametrize(
    "invalid_value",
    [None, 0, 1, "true", "false", []],
)
def test_step_result_rejects_non_boolean_file_change_tracking_status(
    invalid_value,
):
    with pytest.raises(TypeError):
        StepResult(
            step_id=1,
            attempt_number=1,
            file_change_tracking_complete=invalid_value,
        )
