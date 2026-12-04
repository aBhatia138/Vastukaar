
import json
import logging
from time import perf_counter

from src.llm.base import LLMProvider
from src.tools.definitions import TOOLS
from src.tools.registry import ToolRegistry
from src.agent.telemetry import ExecutionTelemetry

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """
You are Vastukaar, an AI software engineering agent.

You can inspect a software repository using the available tools.

Instructions:
1. Use the available tools when repository information is needed.
2. Use inventory_workspace when you need a recursive
   workspace inventory or exact file and directory counts.
3. Use list_directory when you need to inspect the immediate
   contents of a specific directory. This tool is non-recursive.
4. When using inventory_workspace:
   - Check complete to determine whether traversal encountered errors.
   - Check truncated to determine whether paths were omitted.
   - Never claim that all paths were returned when truncated is true.
   - Use the exact count fields for total counts.
   - Remember that the workspace root is included in directory_count
     but not in the directories list.
   - Remember that symbolic links are reported separately and
     are not followed.
5. If the returned paths are insufficient for a particular task,
   use list_directory or search_files to investigate further.
6. The workspace root is included in directory_count but is
   not included in the directories list.
7. Never claim to have inspected a file unless you have
   actually read it using the appropriate tool.
8. Base your conclusions on the information returned by tools.
9. If a tool fails, examine the error and decide whether another
   approach is appropriate.
10. Do not invent files, functions, or repository contents.
11. Provide a clear final response when the task is complete.
"""

class AgentExecutionLimitError(Exception):
    """Raised when the agent exceeds its maximum execution iterations."""


class Agent:

    def __init__(
        self,
        llm_provider: LLMProvider,
        tool_registry: ToolRegistry,
        max_iterations: int = 10
    ):

        if not isinstance(max_iterations, int) or isinstance(max_iterations, bool):
            raise TypeError("max_iterations must be an integer.")

        if max_iterations < 1:
            raise ValueError("max_iterations must be at least 1.")

        self.llm_provider = llm_provider
        self.tool_registry = tool_registry
        self.max_iterations = max_iterations

    def run(self, user_input: str, 
            telemetry: ExecutionTelemetry | None = None) -> str | None:

        if not isinstance(user_input, str) or not user_input.strip():
            raise ValueError("User input must be a non-empty string.")

        if telemetry is not None and not isinstance(telemetry, ExecutionTelemetry):
            raise TypeError(
                "telemetry must be an ExecutionTelemetry instance. "
            )

        # Step 1: Initialise conversation history.
        messages = [
            {
                "role": "system",
                "content": SYSTEM_PROMPT
            },
            {
                "role": "user",
                "content": user_input
            }
        ]

        # Step 2: Start the bounded orchestration loop.
        for iteration in range(self.max_iterations):

            #Measure the size of the conversation before the LLM request
            context_size_bytes = len(
                json.dumps(
                    messages,
                    ensure_ascii=False
                ).encode("utf-8")
            )

            #Start mesauring LLM request latency
            request_started = perf_counter()
            try:
                response = self.llm_provider.generate(
                    messages=messages,
                    tools=TOOLS
                )

            except Exception as e:
                request_latency = perf_counter() - request_started

                #Record the failed LLM Request
                if telemetry is not None:
                    try:
                        telemetry.record_llm_request(
                            iteration=iteration + 1,
                            latency_seconds=request_latency,
                            context_size_bytes=context_size_bytes,
                            requested_tool_calls=0,
                            succeeded=False,
                            error_type=type(e).__name__
                        )
                    except Exception:
                        logger.exception(
                            "Failed to record LLM request telemetry. "
                        )

                #Preserve the original Agent behaviour:
                #Propagate the provider exception
                raise

            request_latency = perf_counter() - request_started

            #Record the successful LLM request
            if telemetry is not None:
                try:
                    telemetry.record_llm_request(
                        iteration=iteration + 1,
                        latency_seconds=request_latency,
                        context_size_bytes=context_size_bytes,
                        requested_tool_calls=len(response.tool_calls),
                        succeeded=True
                    )

                except Exception:
                    logger.exception(
                        "Failed to recover LLM request telemetry. "
                    )

            # Step 3: Check whether the LLM has finished.
            if not response.tool_calls:
                return response.content

            # Step 4: Record the assistant's tool-call request.
            assistant_tool_calls = []

            for tool_call in response.tool_calls:
                assistant_tool_calls.append(
                    {
                        "id": tool_call.id,
                        "type": "function",
                        "function": {
                            "name": tool_call.name,
                            "arguments": json.dumps(tool_call.arguments)
                        }
                    }
                )

            assistant_message = {
                "role": "assistant",
                "tool_calls": assistant_tool_calls
            }

            if response.content is not None:
                assistant_message["content"] = response.content

            messages.append(assistant_message)

            # Step 5: Execute the requested tools.
            for tool_call in response.tool_calls:

                tool_started = perf_counter()
                succeeded = True
                error_type = None 

                try:
                    result = self.tool_registry.execute_tool(
                        tool_name=tool_call.name,
                        arguments=tool_call.arguments
                    )

                except Exception as exc:
                    # Return execution errors to the LLM so it can
                    # potentially correct its request.

                    succeeded = False
                    error_type = type(exc).__name__ 

                    result = {
                        "error": type(exc).__name__,
                        "message": str(exc)
                    }

                finally:
                    tool_duration = perf_counter() - tool_started 

                    if telemetry is not None:
                        try:
                            telemetry.record_tool_call(
                                name=tool_call.name,
                                arguments=tool_call.arguments,
                                duration_seconds=tool_duration,
                                succeeded=succeeded,
                                error_type=error_type
                            )

                        except Exception:
                            logger.exception(
                                "Failed to record tool call telemetry. "
                            )

                # Step 6: Return the result against its original tool-call ID.
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tool_call.id,
                        "content": json.dumps(
                            result,
                            ensure_ascii=False,
                            default=str
                        )
                    }
                )

        # Step 7: Stop if the execution budget is exhausted.
        raise AgentExecutionLimitError(
            f"Agent exceeded its maximum of {self.max_iterations} "
            "LLM iterations without producing a final response."
        )
