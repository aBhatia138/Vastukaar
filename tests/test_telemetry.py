import pytest 
from src.agent.telemetry import ExecutionTelemetry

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
