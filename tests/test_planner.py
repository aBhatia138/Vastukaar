
import json

import pytest

from src.agent.models import StepStatus
from src.agent.planner import (
    InvalidPlanError,
    PlanGenerationError,
    Planner,
)
from src.agent.telemetry import ExecutionTelemetry

from src.llm.models import LLMResponse



class FakeLLMProvider:

    def __init__(self, response):
        self.response = response
        self.calls = []

    def generate(self, messages, tools=None):
        self.calls.append({
            "messages": messages,
            "tools": tools
        })

        return self.response


def create_planner(content):
    response = LLMResponse(
        content=content,
        tool_calls=[]
    )

    provider = FakeLLMProvider(response)

    return Planner(provider), provider


def test_planner_creates_valid_plan():
    response_data = {
        "goal": "Implement a calculator",
        "steps": [
            {
                "id": 1,
                "description": "Inspect repository",
                "depends_on": []
            },
            {
                "id": 2,
                "description": "Implement calculator",
                "depends_on": [1]
            },
            {
                "id": 3,
                "description": "Write tests",
                "depends_on": [2]
            }
        ]
    }

    planner, provider = create_planner(
        json.dumps(response_data)
    )

    plan = planner.create_plan("Implement a calculator")

    assert plan.goal == "Implement a calculator"
    assert len(plan.steps) == 3
    assert plan.steps[0].status == StepStatus.PENDING
    assert plan.steps[1].depends_on == [1]
    assert plan.steps[2].depends_on == [2]
    assert len(provider.calls) == 1


def test_planner_sends_system_and_user_messages():
    planner, provider = create_planner(
        json.dumps({
            "goal": "Implement a calculator",
            "steps": [
                {
                    "id": 1,
                    "description": "Inspect repository",
                    "depends_on": []
                }
            ]
        })
    )

    planner.create_plan("Implement a calculator")

    messages = provider.calls[0]["messages"]

    assert messages[0]["role"] == "system"
    assert messages[1]["role"] == "user"
    assert messages[1]["content"] == "Implement a calculator"
    assert provider.calls[0]["tools"] is None


def test_planner_rejects_empty_user_request():
    planner, _ = create_planner("{}")

    with pytest.raises(ValueError):
        planner.create_plan(" ")


def test_planner_rejects_invalid_json():
    planner, _ = create_planner(
        "This is not valid JSON"
    )

    with pytest.raises(PlanGenerationError):
        planner.create_plan("Implement a calculator")


def test_planner_rejects_empty_response():
    planner, _ = create_planner(" ")

    with pytest.raises(PlanGenerationError):
        planner.create_plan("Implement a calculator")


def test_planner_rejects_missing_schema_field():
    planner, _ = create_planner(
        json.dumps({
            "goal": "Implement a calculator",
            "steps": [
                {
                    "id": 1,
                    "description": "Inspect repository"
                }
            ]
        })
    )

    with pytest.raises(InvalidPlanError):
        planner.create_plan("Implement a calculator")


def test_planner_rejects_additional_properties():
    planner, _ = create_planner(
        json.dumps({
            "goal": "Implement a calculator",
            "steps": [
                {
                    "id": 1,
                    "description": "Inspect repository",
                    "depends_on": [],
                    "execute_python": True
                }
            ]
        })
    )

    with pytest.raises(InvalidPlanError):
        planner.create_plan("Implement a calculator")


def test_planner_rejects_duplicate_step_ids():
    planner, _ = create_planner(
        json.dumps({
            "goal": "Implement a calculator",
            "steps": [
                {
                    "id": 1,
                    "description": "First step",
                    "depends_on": []
                },
                {
                    "id": 1,
                    "description": "Second step",
                    "depends_on": []
                }
            ]
        })
    )

    with pytest.raises(InvalidPlanError):
        planner.create_plan("Implement a calculator")


def test_planner_rejects_unknown_dependencies():
    planner, _ = create_planner(
        json.dumps({
            "goal": "Implement a calculator",
            "steps": [
                {
                    "id": 1,
                    "description": "Implement calculator",
                    "depends_on": [99]
                }
            ]
        })
    )

    with pytest.raises(InvalidPlanError):
        planner.create_plan("Implement a calculator")


def test_planner_rejects_circular_dependencies():
    planner, _ = create_planner(
        json.dumps({
            "goal": "Implement a calculator",
            "steps": [
                {
                    "id": 1,
                    "description": "First step",
                    "depends_on": [2]
                },
                {
                    "id": 2,
                    "description": "Second step",
                    "depends_on": [1]
                }
            ]
        })
    )

    with pytest.raises(InvalidPlanError):
        planner.create_plan("Implement a calculator")


def test_planner_records_successful_llm_request():
    planner, _ = create_planner(
        json.dumps({
            "goal": "Implement calculator",
            "steps": [
                {
                    "id": 1,
                    "description": "Inspect repository",
                    "depends_on": []
                }
            ]
        })
    )

    telemetry = ExecutionTelemetry()

    planner.create_plan(
        "Implement calculator",
        telemetry=telemetry
    )

    metric = telemetry.llm_requests[0]

    assert metric.component == "planner"
    assert metric.step_id is None
    assert metric.iteration == 1
    assert metric.succeeded is True
    assert metric.requested_tool_calls == 0
    assert metric.context_size_bytes > 0


def test_planner_records_provider_failure():
    class FailingProvider:
        def generate(self, messages, tools=None):
            raise RuntimeError("Provider unavailable")

    planner = Planner(FailingProvider())
    telemetry = ExecutionTelemetry()

    with pytest.raises(RuntimeError):
        planner.create_plan(
            "Implement calculator",
            telemetry=telemetry
        )

    metric = telemetry.llm_requests[0]

    assert metric.component == "planner"
    assert metric.succeeded is False
    assert metric.error_type == "RuntimeError"


def test_invalid_plan_still_records_successful_provider_request():
    planner, _ = create_planner("Invalid JSON")
    telemetry = ExecutionTelemetry()

    with pytest.raises(PlanGenerationError):
        planner.create_plan(
            "Implement calculator",
            telemetry=telemetry
        )

    assert len(telemetry.llm_requests) == 1
    assert telemetry.llm_requests[0].succeeded is True


def test_planner_works_without_telemetry():
    planner, _ = create_planner(
        json.dumps({
            "goal": "Implement calculator",
            "steps": [
                {
                    "id": 1,
                    "description": "Inspect repository",
                    "depends_on": []
                }
            ]
        })
    )

    plan = planner.create_plan("Implement calculator")

    assert plan.goal == "Implement calculator"


def test_planner_includes_efficiency_guidelines_in_system_prompt():
    planner, provider = create_planner(
        json.dumps({
            "goal": "Inventory workspace",
            "steps": [
                {
                    "id": 1,
                    "description": "Inventory the workspace and report the results",
                    "depends_on": []
                }
            ]
        })
    )

    planner.create_plan("Inventory this workspace recursively.")

    system_prompt = provider.calls[0]["messages"][0]["content"]

    assert "smallest practical plan" in system_prompt
    assert "Simple tasks generally require 1-2 steps" in system_prompt
    assert "Do not repeat repository inspections" in system_prompt
    assert "Prefer fewer meaningful steps" in system_prompt
    assert "Never sacrifice necessary testing or reliability" in system_prompt


def test_planner_rejects_non_sequential_step_ids():
    planner, _ = create_planner(
        json.dumps({
            "goal": "Implement a calculator",
            "steps": [
                {
                    "id": 1,
                    "description": "Inspect repository",
                    "depends_on": []
                },
                {
                    "id": 3,
                    "description": "Implement calculator",
                    "depends_on": [1]
                }
            ]
        })
    )

    with pytest.raises(
        InvalidPlanError,
        match="sequential step IDs"
    ):
        planner.create_plan("Implement a calculator")


def test_planner_rejects_invalid_provider_response():
    class InvalidResponseProvider:
        def generate(self, messages, tools=None):
            return {"content": "Invalid response"}

    planner = Planner(InvalidResponseProvider())

    with pytest.raises(
        PlanGenerationError,
        match="invalid response object"
    ):
        planner.create_plan("Implement a calculator")


def test_planner_returns_valid_plan_when_telemetry_fails():
    class FailingTelemetry(ExecutionTelemetry):
        def record_llm_request(self, **kwargs):
            raise RuntimeError("Telemetry unavailable")

    planner, _ = create_planner(
        json.dumps({
            "goal": "Implement a calculator",
            "steps": [
                {
                    "id": 1,
                    "description": "Implement calculator",
                    "depends_on": []
                }
            ]
        })
    )

    telemetry = FailingTelemetry()

    plan = planner.create_plan(
        "Implement a calculator",
        telemetry=telemetry
    )

    assert plan.goal == "Implement a calculator"
    assert len(plan.steps) == 1
    assert plan.steps[0].id == 1


def test_planner_preserves_provider_exception_when_telemetry_fails():
    class FailingProvider:
        def generate(self, messages, tools=None):
            raise RuntimeError("Original provider failure")

    class FailingTelemetry(ExecutionTelemetry):
        def record_llm_request(self, **kwargs):
            raise ValueError("Telemetry failure")

    planner = Planner(FailingProvider())
    telemetry = FailingTelemetry()

    with pytest.raises(
        RuntimeError,
        match="Original provider failure"
    ):
        planner.create_plan(
            "Implement a calculator",
            telemetry=telemetry
        )


