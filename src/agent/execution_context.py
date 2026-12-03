from dataclasses import dataclass, field

from src.agent.models import TaskPlan
from src.agent.results import StepResult

@dataclass
class ExecutionContext:
    user_request: str 
    plan: TaskPlan
    current_step_id: int | None = None 

    observations: list[str] = field(default_factory=list)

    #Single source of truth for all execution attempts
    step_results: list[StepResult] = field(default_factory=list)

    def __post_init__(self):
        if not isinstance(self.user_request, str) or not self.user_request.strip():
            raise ValueError("User request must be a non-empty string.")

        if not isinstance(self.plan, TaskPlan):
            raise TypeError("plan must be a TaskPlan instance.")

        if self.current_step_id is not None:
            self._validate_step_id(self.current_step_id)

        if not isinstance(self.observations, list):
            raise TypeError("observations must be a list.")

        if not all(isinstance(item, str) and item.strip() 
                   for item in self.observations):
            raise ValueError("Every observation must be a string.")

        if not isinstance(self.step_results, list):
            raise TypeError("step_results must be a list.")

        #Validate existing structured history and attempt ordering 
        expected_attempts = {}

        for result in self.step_results:
            if not isinstance(result, StepResult):
                raise TypeError("Every step must be a StepResult. ")

            self._validate_step_id(result.step_id)

            expected_attempt = expected_attempts.get(result.step_id, 0) + 1

            if result.attempt_number != expected_attempt:
                raise ValueError(
                    f"Invalid attempt number for step {result.step_id}. "
                    f"Expected {expected_attempt}, got {result.attempt_number}. "
                )

            expected_attempts[result.step_id] = expected_attempt

    def _validate_step_id(self, step_id: int):
        if not isinstance(step_id, int) or isinstance(step_id, bool):
            raise TypeError(
                "step_id must be an integer. "
            )

        if step_id < 1:
            raise ValueError(
                "step_id must be positive. "
            )

        if not any(step.id == step_id for step in self.plan.steps):
            raise ValueError(
                f"Unknown step ID: {step_id}"
            )

    def add_observation(self, observation: str):
        if not isinstance(observation, str) or not observation.strip():
            raise ValueError("observation must be a non-empty string.")

        self.observations.append(observation)

    def record_step_result(self, result: StepResult):
        if not isinstance(result, StepResult):
            raise TypeError(
                "result must be a StepResult instance."
            )

        self._validate_step_id(result.step_id)

        existing_results = self.get_step_results(result.step_id)
        expected_attempt = len(existing_results) + 1

        if result.attempt_number != expected_attempt:
            raise ValueError(
                f"Invalid attempt number for step {result.step_id}. "
                f"Expected {expected_attempt}, got {result.attempt_number}."
            )

        self.step_results.append(result)

    def get_step_results(self, step_id: int) -> list[StepResult]:
        self._validate_step_id(step_id)

        return [
            result for result in self.step_results
            if result.step_id == step_id 
        ]

    def get_latest_step_result(self, step_id: int) -> StepResult | None:
        results = self.get_step_results(step_id)

        if not results:
            return None

        return results[-1]

        