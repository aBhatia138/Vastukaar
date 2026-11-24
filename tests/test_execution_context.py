
import pytest

from src.agent.models import PlanStep, TaskPlan
from src.agent.execution_context import ExecutionContext
from src.agent.results import (
    StepResult,
    ExecutionStatus,
    VerificationStatus,
)


@pytest.fixture
def plan():
    return TaskPlan(
        goal="Implement and test a Python function.",
        steps=[
            PlanStep(id=1, description="Create the function."),
            PlanStep(id=2, description="Write unit tests.", depends_on=[1]),
            PlanStep(id=3, description="Run the tests.", depends_on=[2]),
        ],
    )


@pytest.fixture
def context(plan):
    return ExecutionContext(
        user_request="Implement and test a Python function.",
        plan=plan,
    )


class TestExecutionContextInitialization:

    def test_valid_context(self, context):
        assert context.current_step_id is None
        assert context.observations == []
        assert context.execution_history == []
        assert context.step_results == []

    def test_invalid_user_request(self, plan):
        with pytest.raises(ValueError):
            ExecutionContext(user_request=" ", plan=plan)

    def test_invalid_plan(self):
        with pytest.raises(TypeError):
            ExecutionContext(user_request="Implement a function.", plan="invalid")

    def test_invalid_current_step_id(self, plan):
        with pytest.raises(ValueError):
            ExecutionContext(
                user_request="Implement a function.",
                plan=plan,
                current_step_id=99,
            )

    def test_invalid_observations(self, plan):
        with pytest.raises(TypeError):
            ExecutionContext(
                user_request="Implement a function.",
                plan=plan,
                observations="not a list",
            )

    def test_invalid_execution_history(self, plan):
        with pytest.raises(TypeError):
            ExecutionContext(
                user_request="Implement a function.",
                plan=plan,
                execution_history="not a list",
            )


class TestObservations:

    def test_add_observation(self, context):
        context.add_observation("Function created.")

        assert context.observations == ["Function created."]

    def test_reject_empty_observation(self, context):
        with pytest.raises(ValueError):
            context.add_observation(" ")


class TestStepResults:

    def test_record_first_attempt(self, context):
        result = StepResult(
            step_id=1,
            attempt_number=1,
            execution_status=ExecutionStatus.SUCCEEDED,
        )

        context.record_step_result(result)

        assert len(context.step_results) == 1
        assert context.step_results[0] is result

    def test_record_multiple_attempts(self, context):
        first = StepResult(
            step_id=1,
            attempt_number=1,
            execution_status=ExecutionStatus.SUCCEEDED,
            verification_status=VerificationStatus.FAILED,
        )

        second = StepResult(
            step_id=1,
            attempt_number=2,
            execution_status=ExecutionStatus.SUCCEEDED,
            verification_status=VerificationStatus.VERIFIED,
        )

        context.record_step_result(first)
        context.record_step_result(second)

        assert context.get_step_results(1) == [first, second]
        assert context.get_latest_step_result(1) is second

    def test_reject_incorrect_attempt_number(self, context):
        result = StepResult(
            step_id=1,
            attempt_number=2,
        )

        with pytest.raises(ValueError):
            context.record_step_result(result)

    def test_reject_unknown_step(self, context):
        result = StepResult(
            step_id=99,
            attempt_number=1,
        )

        with pytest.raises(ValueError):
            context.record_step_result(result)

    def test_reject_non_step_result(self, context):
        with pytest.raises(TypeError):
            context.record_step_result({"step_id": 1})

    def test_latest_result_when_no_attempt_exists(self, context):
        assert context.get_latest_step_result(1) is None

    def test_results_are_separated_by_step(self, context):
        first = StepResult(step_id=1, attempt_number=1)
        second = StepResult(step_id=2, attempt_number=1)

        context.record_step_result(first)
        context.record_step_result(second)

        assert context.get_step_results(1) == [first]
        assert context.get_step_results(2) == [second]

    def test_reject_invalid_attempt_order_during_initialization(self, plan):
        result = StepResult(
            step_id=1,
            attempt_number=2,
        )

        with pytest.raises(ValueError):
            ExecutionContext(
                user_request="Implement a function.",
                plan=plan,
                step_results=[result],
            )


class TestLegacyExecutionHistory:

    def test_record_execution(self, context):
        context.record_execution(
            step_id=1,
            status="succeeded",
            result="Function created.",
        )

        assert context.execution_history == [
            {
                "step_id": 1,
                "status": "succeeded",
                "result": "Function created.",
            }
        ]

    def test_reject_unknown_step(self, context):
        with pytest.raises(ValueError):
            context.record_execution(
                step_id=99,
                status="succeeded",
                result="Done.",
            )
