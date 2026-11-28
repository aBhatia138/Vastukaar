import pytest

from src.agent.models import (
    PlanStep,
    TaskPlan,
    StepStatus,
    OrchestrationResult,
    OrchestrationStatus,
)
from src.agent.results import (
    StepResult,
    ExecutionStatus,
    VerificationStatus,
)


@pytest.fixture
def plan():
    return TaskPlan(
        goal="Implement a Python function.",
        steps=[
            PlanStep(id=1, description="Create the function."),
            PlanStep(id=2, description="Test the function."),
        ],
    )


class TestOrchestrationResult:

    def test_valid_result(self, plan):
        step_result = StepResult(
            step_id=1,
            attempt_number=1,
            execution_status=ExecutionStatus.SUCCEEDED,
            verification_status=VerificationStatus.NOT_VERIFIED,
            agent_response="Function created.",
        )

        result = OrchestrationResult(
            goal=plan.goal,
            status=OrchestrationStatus.COMPLETED,
            plan=plan,
            step_results=[step_result],
            message="Execution completed.",
        )

        assert result.step_results == [step_result]
        assert result.completed_steps == []

    def test_default_step_results(self, plan):
        result = OrchestrationResult(
            goal=plan.goal,
            status=OrchestrationStatus.COMPLETED,
            plan=plan,
        )

        assert result.step_results == []

    def test_reject_invalid_step_results_type(self, plan):
        with pytest.raises(TypeError):
            OrchestrationResult(
                goal=plan.goal,
                status=OrchestrationStatus.COMPLETED,
                plan=plan,
                step_results="invalid",
            )

    def test_reject_non_step_result_item(self, plan):
        with pytest.raises(TypeError):
            OrchestrationResult(
                goal=plan.goal,
                status=OrchestrationStatus.COMPLETED,
                plan=plan,
                step_results=[{"step_id": 1}],
            )

    def test_reject_unknown_step_id(self, plan):
        step_result = StepResult(
            step_id=99,
            attempt_number=1,
        )

        with pytest.raises(ValueError):
            OrchestrationResult(
                goal=plan.goal,
                status=OrchestrationStatus.COMPLETED,
                plan=plan,
                step_results=[step_result],
            )

    def test_reject_invalid_attempt_order(self, plan):
        step_result = StepResult(
            step_id=1,
            attempt_number=2,
        )

        with pytest.raises(ValueError):
            OrchestrationResult(
                goal=plan.goal,
                status=OrchestrationStatus.COMPLETED,
                plan=plan,
                step_results=[step_result],
            )

    def test_accept_multiple_attempts(self, plan):
        first = StepResult(
            step_id=1,
            attempt_number=1,
            execution_status=ExecutionStatus.FAILED,
        )

        second = StepResult(
            step_id=1,
            attempt_number=2,
            execution_status=ExecutionStatus.SUCCEEDED,
        )

        result = OrchestrationResult(
            goal=plan.goal,
            status=OrchestrationStatus.COMPLETED,
            plan=plan,
            step_results=[first, second],
        )

        assert result.step_results == [first, second]

    def test_step_status_properties(self, plan):
        plan.steps[0].status = StepStatus.COMPLETED
        plan.steps[1].status = StepStatus.FAILED

        result = OrchestrationResult(
            goal=plan.goal,
            status=OrchestrationStatus.PARTIAL_FAILURE,
            plan=plan,
        )

        assert result.completed_steps == [plan.steps[0]]
        assert result.failed_steps == [plan.steps[1]]
        assert result.blocked_steps == []