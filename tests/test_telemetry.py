import pytest 

from src.agent.telemetry import ExecutionTelemetry
from src.agent.agent import Agent 
from src.llm.models import LLMResponse, ToolCall

class FakeLLMProvider:

    def __init__(self, responses):
        self.responses = list(responses)

    def generate(self, messages, tools=None):
        if not self.responses:
            raise RuntimeError("No fake responses remaining.")

        response = self.responses.pop(0)

        if isinstance(response, Exception):
            raise response

        return response

class FakeToolRegistry:

    def __init__(self, should_fail=False):
        self.should_fail = should_fail
        self.executed_calls = []

    def execute_tool(self, tool_name, arguments):
        self.executed_calls.append({
            "tool_name": tool_name,
            "arguments": arguments
        })

        if self.should_fail:
            raise FileNotFoundError("File does not exist.")

        return {"result": "Tool executed successfully."}

def test_records_successful_llm_request():

    provider = FakeLLMProvider([
        LLMResponse(
            content="Repository inspected.",
            tool_calls=[]
        )
    ])

    registry = FakeToolRegistry()
    telemetry = ExecutionTelemetry()

    agent = Agent(provider, registry)

    result = agent.run(
        "Inspect the repository.",
        telemetry=telemetry
    )

    assert result == "Repository inspected."
    assert len(telemetry.llm_requests) == 1

    metric = telemetry.llm_requests[0]

    assert metric.iteration == 1
    assert metric.latency_seconds >= 0
    assert metric.context_size_bytes > 0
    assert metric.requested_tool_calls == 0
    assert metric.succeeded is True
    assert metric.error_type is None

def test_records_successful_tool_execution():

    provider = FakeLLMProvider([
        LLMResponse(
            content=None,
            tool_calls=[
                ToolCall(
                    id="call_1",
                    name="read_file",
                    arguments={"path": "src/main.py"}
                )
            ]
        ),
        LLMResponse(
            content="File inspected.",
            tool_calls=[]
        )
    ])

    registry = FakeToolRegistry()
    telemetry = ExecutionTelemetry()

    agent = Agent(provider, registry)

    result = agent.run(
        "Read src/main.py.",
        telemetry=telemetry
    )

    assert result == "File inspected."

    assert len(telemetry.llm_requests) == 2
    assert len(telemetry.tool_calls) == 1

    tool_metric = telemetry.tool_calls[0]

    assert tool_metric.name == "read_file"
    assert tool_metric.succeeded is True
    assert tool_metric.error_type is None
    assert tool_metric.duration_seconds >= 0

    #The second request includes the tool interaction
    #so its message payload should be larger
    assert (
        telemetry.llm_requests[1].context_size_bytes
        > telemetry.llm_requests[0].context_size_bytes
    )

def test_records_failed_tool_execution():

    provider = FakeLLMProvider([
        LLMResponse(
            content=None,
            tool_calls=[
                ToolCall(
                    id="call_1",
                    name="read_file",
                    arguments={"path": "missing.py"}
                )
            ]
        ),
        LLMResponse(
            content="The requested file could not be found.",
            tool_calls=[]
        )
    ])

    registry = FakeToolRegistry(should_fail=True)
    telemetry = ExecutionTelemetry()

    agent = Agent(provider, registry)

    result = agent.run(
        "Read missing.py.",
        telemetry=telemetry
    )

    assert result == "The requested file could not be found."

    assert len(telemetry.tool_calls) == 1

    metric = telemetry.tool_calls[0]

    assert metric.succeeded is False
    assert metric.error_type == "FileNotFoundError"

def test_records_repeated_tool_calls():

    repeated_call = ToolCall(
        id="call_1",
        name="list_directory",
        arguments={"path": "src/agent"}
    )

    provider = FakeLLMProvider([
        LLMResponse(
            content=None,
            tool_calls=[repeated_call]
        ),
                LLMResponse(
            content=None,
            tool_calls=[
                ToolCall(
                    id="call_2",
                    name="list_directory",
                    arguments={"path": "src/agent"}
                )
            ]
        ),
        LLMResponse(
            content="Inspection complete.",
            tool_calls=[]
        )
    ])

    registry = FakeToolRegistry()
    telemetry = ExecutionTelemetry()

    agent = Agent(provider, registry)

    result = agent.run(
        "Inspect src/agent.",
        telemetry=telemetry
    )

    assert result == "Inspection complete."

    assert len(telemetry.tool_calls) == 2

    assert telemetry.tool_calls[0].repeated is False
    assert telemetry.tool_calls[1].repeated is True

def test_records_failed_llm_request_and_reraises_exception():

    provider = FakeLLMProvider([
        RuntimeError("Simulated provider failure.")
    ])

    registry = FakeToolRegistry()
    telemetry = ExecutionTelemetry()

    agent = Agent(provider, registry)

    with pytest.raises(
        RuntimeError,
        match="Simulated provider failure."
    ):
        agent.run(
            "Inspect the repository.",
            telemetry=telemetry
        )

    assert len(telemetry.llm_requests) == 1

    metric = telemetry.llm_requests[0]

    assert metric.succeeded is False
    assert metric.error_type == "RuntimeError"
    assert metric.requested_tool_calls == 0

def test_agent_works_without_telemetry():

    provider = FakeLLMProvider([
        LLMResponse(
            content="Task completed.",
            tool_calls=[]
        )
    ])

    registry = FakeToolRegistry()
    agent = Agent(provider, registry)

    result = agent.run("Complete a simple task.")

    assert result == "Task completed."

def test_rejects_invalid_telemetry_object():

    provider = FakeLLMProvider([])
    registry = FakeToolRegistry()

    agent = Agent(provider, registry)

    with pytest.raises(TypeError):
        agent.run(
            "Inspect the repository.",
            telemetry={}
        )

def test_records_llm_request():
    telemetry = ExecutionTelemetry()

    telemetry.record_llm_request(
        iteration=1,
        latency_seconds=2.5,
        context_size_bytes=1200,
        requested_tool_calls=2
    )

    assert len(telemetry.llm_requests) == 1

    metric = telemetry.llm_requests[0]

    assert metric.iteration == 1
    assert metric.latency_seconds == 2.5
    assert metric.context_size_bytes == 1200
    assert metric.requested_tool_calls == 2

def test_records_successful_tool_call():
    telemetry = ExecutionTelemetry()

    telemetry.record_tool_call(
        name="read_file",
        arguments={"path": "src/main.py"},
        duration_seconds=0.15,
        succeeded=True
    )

    assert len(telemetry.tool_calls) == 1

    metric = telemetry.tool_calls[0]

    assert metric.name == "read_file"
    assert metric.succeeded is True
    assert metric.repeated is False
    assert metric.error_type is None


def test_records_failed_tool_call():
    telemetry = ExecutionTelemetry()

    telemetry.record_tool_call(
        name="read_file",
        arguments={"path": "missing.py"},
        duration_seconds=0.05,
        succeeded=False,
        error_type="FileNotFoundError"
    )

    metric = telemetry.tool_calls[0]

    assert metric.succeeded is False
    assert metric.error_type == "FileNotFoundError"


def test_detects_repeated_tool_calls():
    telemetry = ExecutionTelemetry()

    arguments = {"path": "src/agent"}

    telemetry.record_tool_call(
        name="list_directory",
        arguments=arguments,
        duration_seconds=0.1,
        succeeded=True
    )

    telemetry.record_tool_call(
        name="list_directory",
        arguments=arguments,
        duration_seconds=0.1,
        succeeded=True
    )

    telemetry.record_tool_call(
        name="list_directory",
        arguments=arguments,
        duration_seconds=0.1,
        succeeded=True
    )

    assert telemetry.tool_calls[0].repeated is False
    assert telemetry.tool_calls[1].repeated is True
    assert telemetry.tool_calls[2].repeated is True


def test_different_arguments_are_not_repeated():
    telemetry = ExecutionTelemetry()

    telemetry.record_tool_call(
        name="read_file",
        arguments={"path": "src/main.py"},
        duration_seconds=0.1,
        succeeded=True
    )

    telemetry.record_tool_call(
        name="read_file",
        arguments={"path": "src/config.py"},
        duration_seconds=0.1,
        succeeded=True
    )

    assert telemetry.tool_calls[0].repeated is False
    assert telemetry.tool_calls[1].repeated is False


def test_calculates_summary():
    telemetry = ExecutionTelemetry()

    telemetry.record_llm_request(1, 2.0, 1000, 1)
    telemetry.record_llm_request(2, 3.0, 1500, 0)

    telemetry.record_tool_call(
        "read_file",
        {"path": "a.py"},
        0.2,
        True
    )

    telemetry.record_tool_call(
        "read_file",
        {"path": "b.py"},
        0.3,
        False,
        "FileNotFoundError"
    )

    summary = telemetry.summary()

    assert summary["llm_request_count"] == 2
    assert summary["total_llm_latency_seconds"] == 5.0
    assert summary["average_llm_latency_seconds"] == 2.5

    assert summary["tool_call_count"] == 2
    assert summary["failed_tool_call_count"] == 1
    assert summary["total_tool_duration_seconds"] == 0.5

    assert summary["max_context_size_bytes"] == 1500
    assert summary["tool_calls_by_name"] == {"read_file": 2}


def test_empty_telemetry_has_valid_summary():
    telemetry = ExecutionTelemetry()

    summary = telemetry.summary()

    assert summary["llm_request_count"] == 0
    assert summary["tool_call_count"] == 0
    assert summary["average_llm_latency_seconds"] == 0.0
    assert summary["max_context_size_bytes"] == 0


def test_rejects_invalid_llm_iteration():
    telemetry = ExecutionTelemetry()

    with pytest.raises(ValueError):
        telemetry.record_llm_request(
            iteration=0,
            latency_seconds=1.0,
            context_size_bytes=100,
            requested_tool_calls=0
        )


def test_rejects_negative_latency():
    telemetry = ExecutionTelemetry()

    with pytest.raises(ValueError):
        telemetry.record_llm_request(
            iteration=1,
            latency_seconds=-1.0,
            context_size_bytes=100,
            requested_tool_calls=0
        )


def test_rejects_invalid_tool_arguments():
    telemetry = ExecutionTelemetry()

    with pytest.raises(TypeError):
        telemetry.record_tool_call(
            name="read_file",
            arguments="src/main.py",
            duration_seconds=0.1,
            succeeded=True
        )

def test_records_llm_component_and_step_id():
    telemetry = ExecutionTelemetry()

    telemetry.record_llm_request(
        iteration=1,
        latency_seconds=1.5,
        context_size_bytes=1000,
        requested_tool_calls=0,
        component="agent",
        step_id=2
    )

    metric = telemetry.llm_requests[0]

    assert metric.component == "agent"
    assert metric.step_id == 2 

def test_llm_request_defaults_to_agent_component():
    telemetry = ExecutionTelemetry()

    telemetry.record_llm_request(
        iteration=1,
        latency_seconds=1.0,
        context_size_bytes=100,
        requested_tool_calls=0
    )

    metric = telemetry.llm_requests[0]

    assert metric.component == "agent"
    assert metric.step_id is None

def test_rejects_invalid_llm_component():
    telemetry = ExecutionTelemetry()

    with pytest.raises(ValueError):
        telemetry.record_llm_request(
            iteration=1,
            latency_seconds=1.0,
            context_size_bytes=100,
            requested_tool_calls=0,
            component=" "
        )


def test_rejects_invalid_step_id():
    telemetry = ExecutionTelemetry()

    with pytest.raises(ValueError):
        telemetry.record_llm_request(
            iteration=1,
            latency_seconds=1.0,
            context_size_bytes=100,
            requested_tool_calls=0,
            step_id=True
        )

def test_tool_call_fingerprint_ignores_dictionary_key_order():

    telemetry = ExecutionTelemetry()

    telemetry.record_tool_call(
        name="search_files",
        arguments={
            "query": "GroqProvider",
            "max_results": 10
        },
        duration_seconds=0.1,
        succeeded=True
    )

    telemetry.record_tool_call(
        name="search_files",
        arguments={
            "max_results": 10,
            "query": "GroqProvider"
        },
        duration_seconds=0.1,
        succeeded=True
    )

    assert telemetry.tool_calls[0].repeated is False
    assert telemetry.tool_calls[1].repeated is True

def test_failed_tool_call_is_still_counted_as_repeated():

    telemetry = ExecutionTelemetry()

    arguments = {"path": "missing.py"}

    telemetry.record_tool_call(
        name="read_file",
        arguments=arguments,
        duration_seconds=0.1,
        succeeded=False,
        error_type="FileNotFoundError"
    )

    telemetry.record_tool_call(
        name="read_file",
        arguments=arguments,
        duration_seconds=0.1,
        succeeded=True
    )

    assert telemetry.tool_calls[0].repeated is False
    assert telemetry.tool_calls[1].repeated is True

def test_summary_includes_failed_llm_requests_and_repeated_calls():

    telemetry = ExecutionTelemetry()

    telemetry.record_llm_request(
        iteration=1,
        latency_seconds=1.0,
        context_size_bytes=100,
        requested_tool_calls=1,
        succeeded=True
    )

    telemetry.record_llm_request(
        iteration=2,
        latency_seconds=2.0,
        context_size_bytes=200,
        requested_tool_calls=0,
        succeeded=False,
        error_type="RuntimeError"
    )

    arguments = {"path": "src/main.py"}

    telemetry.record_tool_call(
        name="read_file",
        arguments=arguments,
        duration_seconds=0.1,
        succeeded=True
    )

    telemetry.record_tool_call(
        name="read_file",
        arguments=arguments,
        duration_seconds=0.2,
        succeeded=False,
        error_type="FileNotFoundError"
    )

    summary = telemetry.summary()

    assert summary["llm_request_count"] == 2
    assert summary["failed_llm_request_count"] == 1

    assert summary["tool_call_count"] == 2
    assert summary["failed_tool_call_count"] == 1
    assert summary["repeated_tool_call_count"] == 1

def test_finish_stops_execution_duration_and_is_idempotent(monkeypatch):

    import src.agent.telemetry as telemetry_module

    telemetry = ExecutionTelemetry()

    # Explicitly control the starting timestamp.
    telemetry._started_at = 100.0

    # Mock the performance counter used by finish().
    monkeypatch.setattr(
        telemetry_module,
        "perf_counter",
        lambda: 105.0
    )

    telemetry.finish()

    first_duration = telemetry.total_duration_seconds

    # A second finish must not change the recorded finish time.
    telemetry.finish()

    second_duration = telemetry.total_duration_seconds

    assert first_duration == 5.0
    assert second_duration == 5.0

def test_agent_continues_when_llm_telemetry_recording_fails():

    provider = FakeLLMProvider([
        LLMResponse(
            content="Task completed.",
            tool_calls=[]
        )
    ])

    registry = FakeToolRegistry()
    telemetry = ExecutionTelemetry()

    def failing_record(*args, **kwargs):
        raise RuntimeError("Telemetry failure.")

    telemetry.record_llm_request = failing_record

    agent = Agent(provider, registry)

    result = agent.run(
        "Complete a simple task.",
        telemetry=telemetry
    )

    assert result == "Task completed."

def test_agent_continues_when_tool_telemetry_recording_fails():

    provider = FakeLLMProvider([
        LLMResponse(
            content=None,
            tool_calls=[
                ToolCall(
                    id="call_1",
                    name="read_file",
                    arguments={"path": "src/main.py"}
                )
            ]
        ),
        LLMResponse(
            content="File inspected.",
            tool_calls=[]
        )
    ])

    registry = FakeToolRegistry()
    telemetry = ExecutionTelemetry()

    def failing_record(*args, **kwargs):
        raise RuntimeError("Telemetry failure.")

    telemetry.record_tool_call = failing_record

    agent = Agent(provider, registry)

    result = agent.run(
        "Read src/main.py.",
        telemetry=telemetry
    )

    assert result == "File inspected."
    assert len(registry.executed_calls) == 1


def test_agent_records_supplied_step_id():

    provider = FakeLLMProvider([
        LLMResponse(
            content="Step completed.",
            tool_calls=[]
        )
    ])

    registry = FakeToolRegistry()
    telemetry = ExecutionTelemetry()
    agent = Agent(provider, registry)

    result = agent.run(
        "Execute step 2.",
        telemetry=telemetry,
        step_id=2
    )

    assert result == "Step completed."
    assert len(telemetry.llm_requests) == 1
    assert telemetry.llm_requests[0].step_id == 2


def test_agent_preserves_step_id_across_multiple_iterations():

    provider = FakeLLMProvider([
        LLMResponse(
            content=None,
            tool_calls=[
                ToolCall(
                    id="call_1",
                    name="read_file",
                    arguments={"path": "src/main.py"}
                )
            ]
        ),
        LLMResponse(
            content="Step completed.",
            tool_calls=[]
        )
    ])

    registry = FakeToolRegistry()
    telemetry = ExecutionTelemetry()
    agent = Agent(provider, registry)

    result = agent.run(
        "Execute step 3.",
        telemetry=telemetry,
        step_id=3
    )

    assert result == "Step completed."
    assert len(telemetry.llm_requests) == 2

    assert [
        metric.step_id for metric in telemetry.llm_requests
    ] == [3, 3]


def test_agent_records_step_id_for_failed_llm_request():

    provider = FakeLLMProvider([
        RuntimeError("Simulated provider failure.")
    ])

    registry = FakeToolRegistry()
    telemetry = ExecutionTelemetry()
    agent = Agent(provider, registry)

    with pytest.raises(
        RuntimeError,
        match="Simulated provider failure."
    ):
        agent.run(
            "Execute step 4.",
            telemetry=telemetry,
            step_id=4
        )

    assert len(telemetry.llm_requests) == 1

    metric = telemetry.llm_requests[0]

    assert metric.step_id == 4
    assert metric.succeeded is False
    assert metric.error_type == "RuntimeError"


def test_agent_records_none_when_step_id_is_not_supplied():

    provider = FakeLLMProvider([
        LLMResponse(
            content="Task completed.",
            tool_calls=[]
        )
    ])

    registry = FakeToolRegistry()
    telemetry = ExecutionTelemetry()
    agent = Agent(provider, registry)

    result = agent.run(
        "Complete a standalone task.",
        telemetry=telemetry
    )

    assert result == "Task completed."
    assert len(telemetry.llm_requests) == 1
    assert telemetry.llm_requests[0].step_id is None


@pytest.mark.parametrize(
    ("invalid_step_id", "expected_exception"),
    [
        ("2", TypeError),
        (2.0, TypeError),
        (True, TypeError),
        (False, TypeError),
        (0, ValueError),
        (-1, ValueError),
    ]
)
def test_agent_rejects_invalid_step_id(
    invalid_step_id,
    expected_exception
):

    provider = FakeLLMProvider([])
    registry = FakeToolRegistry()
    agent = Agent(provider, registry)

    with pytest.raises(expected_exception):
        agent.run(
            "Execute a task.",
            step_id=invalid_step_id
        )
