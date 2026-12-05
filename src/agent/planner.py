import json
import logging 
from time import perf_counter

from jsonschema import validate
from jsonschema.exceptions import ValidationError

from src.agent.models import PlanStep, TaskPlan
from src.agent.telemetry import ExecutionTelemetry
from src.llm.base import LLMProvider
from src.llm.models import LLMResponse 

logger = logging.getLogger(__name__)


PLAN_SCHEMA = {
    "type": "object",
    "properties": {
        "goal": {
            "type": "string",
            "minLength": 1,
            "maxLength": 500
        },
        "steps": {
            "type": "array",
            "minItems": 1,
            "maxItems": 20,
            "items": {
                "type": "object",
                "properties": {
                    "id": {
                        "type": "integer",
                        "minimum": 1
                    },
                    "description": {
                        "type": "string",
                        "minLength": 1,
                        "maxLength": 500
                    },
                    "depends_on": {
                        "type": "array",
                        "items": {
                            "type": "integer",
                            "minimum": 1
                        },
                        "uniqueItems": True
                    }
                },
                "required": [
                    "id",
                    "description",
                    "depends_on"
                ],
                "additionalProperties": False
            }
        }
    },
    "required": ["goal", "steps"],
    "additionalProperties": False
}


SYSTEM_PROMPT = """
You are the planning component of Vastukaar, an autonomous
software engineering agent.

Your responsibility is to convert a user's software engineering
request into a clear, efficient, and actionable execution plan.

Your primary objective is to produce the smallest practical plan
that can accomplish the user's request reliably.

PLANNING PRINCIPLES:

1. Understand the user's actual objective before decomposing it.

2. Choose the number of steps according to task complexity:
   - Simple tasks generally require 1-2 steps.
   - Moderate tasks generally require 2-5 steps.
   - Complex engineering tasks may require more steps.
   These are guidelines, not fixed limits.

3. Every step must represent a meaningful unit of work that
   produces a useful result.

4. Avoid splitting one logical operation into multiple artificial
   steps merely to describe its individual subactivities.

5. Do not create separate steps for formatting, summarizing,
   or presenting results when these activities can naturally be
   performed as part of the main task.

6. Do not repeat repository inspections or tool operations when
   previously obtained results are sufficient.

7. Do not create separate validation steps for trivial tasks
   when validation can be performed within the relevant step.

8. For software implementation tasks, include appropriate
   repository inspection, implementation, and testing stages.

9. For complex tasks, decompose work into logical stages with
   explicit dependencies.

10. Use dependencies only when one step genuinely requires
    another step's output.

11. Do not create steps that are unrelated to the user's objective.

12. Do not include work that has already been completed.

13. Do not claim that any step has already been executed.

14. Do not include code or tool calls in the plan.

15. Never sacrifice necessary testing or reliability merely
    to reduce the number of steps.

16. Prefer fewer meaningful steps over many trivial steps.

PLAN VALIDATION RULES:

- Every dependency must refer to an existing step ID.
- Do not create circular dependencies.
- Use sequential positive integer IDs beginning with 1.
- Every step must have a clear, actionable description.
- Include only the steps necessary to achieve the objective.
- The plan must contain between 1 and 20 steps.

Return only valid JSON. Do not use Markdown code fences.

The JSON must follow this structure:

{
    "goal": "A concise description of the objective",
    "steps": [
        {
            "id": 1,
            "description": "Description of the first step",
            "depends_on": []
        }
    ]
}

Every step must include all three fields.
Do not include additional fields.
"""

class PlanGenerationError(Exception):
    #Raised when the LLM cannot produce a usable plan
    pass

class InvalidPlanError(Exception):
    #Raised when the generated plan violates planning rules
    pass

class Planner:

    def _record_telemetry(self, telemetry, **kwargs):
        if telemetry is None:
            return 

        try:
            telemetry.record_llm_request(**kwargs)

        except Exception as e:
            logger.exception(
                "Failed to record Planner LLM request telemetry. "
            )

    def __init__(self, llm_provider: LLMProvider):
        self.llm_provider = llm_provider

    def create_plan(
        self,
        user_request: str,
        telemetry: ExecutionTelemetry | None = None
    ):
        if not isinstance(user_request, str) or not user_request.strip():
            raise ValueError(
                "User request must be a non-empty string."
            )

        if telemetry is not None and not isinstance(
            telemetry, ExecutionTelemetry
        ):
            raise TypeError(
                "telemetry must be an ExecutionTelemetry instance or None."
            )

        messages = [
            {
                "role": "system",
                "content": SYSTEM_PROMPT
            },
            {
                "role": "user",
                "content": user_request
            }
        ]

        context_size_bytes = len(
            json.dumps(
                messages,
                ensure_ascii=False
            ).encode("utf-8")
        )

        started_at = perf_counter()

        # --------------------------------------------------
        # 1. Invoke the planning LLM
        # --------------------------------------------------

        try:
            response = self.llm_provider.generate(messages=messages)

        except Exception as exc:
            latency_seconds = perf_counter() - started_at

            self._record_telemetry(
                telemetry,
                iteration=1,
                latency_seconds=latency_seconds,
                context_size_bytes=context_size_bytes,
                requested_tool_calls=0,
                succeeded=False,
                error_type=type(exc).__name__,
                component="planner",
                step_id=None
            )

            raise

        # --------------------------------------------------
        # 2. Record successful provider invocation
        # --------------------------------------------------

        latency_seconds = perf_counter() - started_at

        requested_tool_calls = (
            len(response.tool_calls)
            if isinstance(response, LLMResponse)
            else 0
        )

        self._record_telemetry(
            telemetry,
            iteration=1,
            latency_seconds=latency_seconds,
            context_size_bytes=context_size_bytes,
            requested_tool_calls=requested_tool_calls,
            succeeded=True,
            component="planner",
            step_id=None
        )

        # --------------------------------------------------
        # 3. Validate the provider response
        # --------------------------------------------------

        if not isinstance(response, LLMResponse):
            raise PlanGenerationError(
                "The planning provider returned an invalid response object."
            )

        if response.tool_calls:
            raise PlanGenerationError(
                "The planning model returned tool calls instead of a plan."
            )

        if not isinstance(response.content, str) or not response.content.strip():
            raise PlanGenerationError(
                "The planning model returned an empty response."
            )

        # --------------------------------------------------
        # 4. Parse the generated JSON
        # --------------------------------------------------

        try:
            plan_data = json.loads(response.content)

        except json.JSONDecodeError as e:
            raise PlanGenerationError(
                "The planning model returned invalid JSON."
            ) from e

        # --------------------------------------------------
        # 5. Validate the JSON against the plan schema
        # --------------------------------------------------

        try:
            validate(
                instance=plan_data,
                schema=PLAN_SCHEMA
            )

        except ValidationError as e:
            raise InvalidPlanError(
                f"Generated plan does not match required schema: {e.message}"
            ) from e

        # --------------------------------------------------
        # 6. Enforce sequential step IDs
        # --------------------------------------------------

        step_ids = [
            step["id"]
            for step in plan_data["steps"]
        ]

        expected_step_ids = list(range(1, len(step_ids) + 1))

        if step_ids != expected_step_ids:
            raise InvalidPlanError(
                "Generated plan must use sequential step IDs beginning at 1."
            )

        # --------------------------------------------------
        # 7. Construct and validate the TaskPlan
        # --------------------------------------------------

        try:
            steps = [
                PlanStep(
                    id=step["id"],
                    description=step["description"],
                    depends_on=step["depends_on"]
                )
                for step in plan_data["steps"]
            ]

            return TaskPlan(
                goal=plan_data["goal"],
                steps=steps
            )

        except (TypeError, ValueError) as e:
            raise InvalidPlanError(
                f"Generated plan violates planning rules: {e}"
            ) from e