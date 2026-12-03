import hashlib 
import json 
import math 
from dataclasses import dataclass, field
from time import perf_counter

@dataclass(frozen=True)
class LLMRequestMetric:
    iteration: int
    latency_seconds: float 
    context_size_bytes: int 
    requested_tool_calls: int 
    succeeded: bool 
    error_type: str | None 
    component: str = "agent"
    step_id: int | None = None 

@dataclass(frozen=True)
class ToolCallMetric:
    name: str 
    duration_seconds: float 
    succeeded: bool 
    error_type: str | None 
    repeated: bool 

@dataclass 
class ExecutionTelemetry:
    llm_requests: list[LLMRequestMetric] = field(default_factory=list)
    tool_calls: list[ToolCallMetric] = field(default_factory=list)

    _started_at: float = field(
        default_factory=perf_counter,
        init=False,
        repr=False
    )

    _finished_at: float | None = field(
        default=None,
        init=False,
        repr=False
    )

    _tool_call_fingerprints: dict[str, int] = field(
        default_factory=dict,
        init=False,
        repr=False
    )

    def record_llm_request(
            self,
            iteration: int,
            latency_seconds: float,
            context_size_bytes: int,
            requested_tool_calls: int,
            succeeded: bool = True,
            error_type: str | None = None,
            component: str = "agent",
            step_id: int | None = None 
    ) -> None:
        if (
            not isinstance(iteration, int)
            or isinstance(iteration, bool)
            or iteration < 1
        ):
            raise ValueError(
                "iteration must be a positive interger. "
            )

        if (
            not isinstance(latency_seconds, (int, float))
            or isinstance(latency_seconds, bool)
            or not math.isfinite(latency_seconds)
            or latency_seconds < 0
        ):
            raise ValueError(
                "latency_seconds must be a finite non-negative number. "
            )

        if (
            not isinstance(context_size_bytes, int)
            or isinstance(context_size_bytes, bool)
            or context_size_bytes < 0
        ):
            raise ValueError(
                "context_size_bytes must be a non-negative integer. "
            )

        if (
            not isinstance(requested_tool_calls, int)
            or isinstance(requested_tool_calls, bool)
            or requested_tool_calls < 0
        ):
            raise ValueError(
                "requested_tool_calls must be a non-negative integer. "
            )

        if not isinstance(succeeded, bool):
            raise TypeError(
                "succeeded must be a boolean. "
            )

        if error_type is not None and not isinstance(error_type, str):
            raise TypeError(
                "error_type must be a string or None. "
            )

        if not isinstance(component, str) or not component.strip():
            raise ValueError(
                "component must be a non-empty string. "
            )

        if step_id is not None and (
            not isinstance(step_id, int)
            or isinstance(step_id, bool)
            or step_id < 1
        ):
            raise ValueError(
                "step_id must be a positive integer or None. "
            )

        self.llm_requests.append(
            LLMRequestMetric(
                iteration=iteration,
                latency_seconds=latency_seconds,
                context_size_bytes=context_size_bytes,
                requested_tool_calls=requested_tool_calls,
                succeeded=succeeded,
                error_type=error_type,
                component=component,
                step_id=step_id
            )
        )

    def record_tool_call(
            self,
            name: str,
            arguments: dict,
            duration_seconds: float,
            succeeded: bool,
            error_type: str | None = None
    ) -> None:
        if not isinstance(name, str) or not name.strip():
            raise ValueError(
                "Tool name must be a non-empty string. "
            )

        if not isinstance(arguments, dict):
            raise TypeError(
                "Tool arguments must be a dictionary. "
            )

        if (
            not isinstance(duration_seconds, (int, float))
            or isinstance(duration_seconds, bool)
            or not math.isfinite(duration_seconds)
            or duration_seconds < 0
        ):
            raise ValueError(
                "duration_seconds must be a finite non-negative number. "
            )

        if not isinstance(succeeded, bool):
            raise TypeError(
                "succeeded must be a boolean. "
            )

        if error_type is not None and not isinstance(error_type, str):
            raise TypeError(
                "error_type must be a string or None. "
            )

        fingerprint_source = json.dumps(
            {
                "name": name,
                "arguments": arguments
            },
            sort_keys=True,
            separators=(",",":"),
            ensure_ascii=False
        )

        fingerprint = hashlib.sha256(
            fingerprint_source.encode("utf-8")
        ).hexdigest()

        previous_calls = self._tool_call_fingerprints.get(fingerprint, 0)
        repeated = previous_calls > 0

        self._tool_call_fingerprints[fingerprint] = previous_calls + 1

        self.tool_calls.append(
            ToolCallMetric(
                name=name,
                duration_seconds=float(duration_seconds),
                succeeded=succeeded,
                error_type=error_type,
                repeated=repeated
            )
        )

    def finish(self) -> None:
        if self._finished_at is None:
            self._finished_at = perf_counter()

    @property
    def total_duration_seconds(self) -> float:
        end_time = (
            self._finished_at
            if self._finished_at is not None
            else perf_counter()
        )

        return end_time - self._started_at

    def summary(self) -> dict:
        llm_latencies = [
            metric.latency_seconds
            for metric in self.llm_requests
        ]

        tool_durations = [
            metric.duration_seconds
            for metric in self.tool_calls
        ]

        return {
            "total_duration_seconds": self.total_duration_seconds,
            "llm_request_count": len(self.llm_requests),
            "total_llm_latency_seconds": sum(llm_latencies),
            "average_llm_latency_seconds": (
                sum(llm_latencies) / len(llm_latencies)
                if llm_latencies else 0.0
            ),
            "tool_call_count": len(self.tool_calls),
            "failed_tool_call_count": sum(
                not metric.succeeded for metric in self.tool_calls
            ),
            "repeated_tool_call_count": sum(
                metric.repeated for metric in self.tool_calls
            ),
            "total_tool_duration_seconds": sum(tool_durations),
            "max_context_size_bytes": max(
                (
                    metric.context_size_bytes
                    for metric in self.llm_requests
                ),
                default=0
            ),
            "tool_calls_by_name": {
                name: sum(
                    metric.name == name for metric in self.tool_calls
                )
                for name in sorted(
                    {metric.name for metric in self.tool_calls}
                )
            },
            "failed_llm_request_count": sum(
                not metric.succeeded for metric in self.llm_requests
            )
        }
