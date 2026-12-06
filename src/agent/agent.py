
import json
import logging
from time import perf_counter
from typing import Callable

from src.agent.results import FileChange, FileChangeType
from src.llm.base import LLMProvider
from src.tools.definitions import TOOLS
from src.tools.registry import ToolRegistry
from src.agent.telemetry import ExecutionTelemetry

logger = logging.getLogger(__name__)



SYSTEM_PROMPT = """
You are Vastukaar, an AI software engineering agent.

You can inspect a software repository using the available tools.

GENERAL INSTRUCTIONS

1. Use the available tools when repository information is needed.
2. Treat the original user request as the authoritative source
   of requirements for the task.
3. Identify and preserve every explicitly requested deliverable.
4. Do not omit any explicitly requested deliverable.
5. Do not silently introduce additional requirements,
   measurements, investigations, or deliverables.
6. Perform only the work necessary to satisfy the user's request.
   Use the minimum number of tool calls necessary to complete
   the task reliably.
7. If additional investigation is genuinely necessary,
   explain why it is needed.
7. Base conclusions on actual tool results.
8. Never claim to have inspected a file unless you have
   actually read it using the appropriate tool.
9. Do not invent files, functions, repository contents,
   execution results, or measurements.
10. If a tool fails, examine the error and decide whether
    another approach is appropriate.
11. Report errors, limitations, and incomplete work honestly.
12. Before producing the final response, check that every
    explicitly requested deliverable has been addressed.

REPOSITORY TOOL SELECTION

13. Use inventory_workspace when you need a recursive
    workspace inventory or exact file and directory counts.
14. Use list_directory when you need to inspect the immediate
    contents of a specific directory. This tool is non-recursive.
15. Use search_files when you need to locate files or search
    their contents.
16. Reuse information already returned by previous tool calls.
17. Do not repeat a successful tool call unless new information
    is genuinely required.
18. Use the minimum number of tool calls necessary to complete
    the task reliably.
19. Do not read files when the information already available
    from another tool is sufficient for the task.

INVENTORY WORKSPACE SEMANTICS


INVENTORY WORKSPACE SEMANTICS

20. When using inventory_workspace, interpret its count fields
    according to their exact definitions:

    - file_count is the number of files identified during traversal.
    - subdirectory_count excludes the workspace root.
    - directory_count includes the workspace root.
    - total_entries equals file_count + directory_count.
    - symlink_count is reported separately in symlink_count
      and is excluded from total_entries.

21. The workspace root is included in directory_count but is
    not included in the directories list.

22. Symbolic links are reported separately and are not followed.

23. Check complete to determine whether filesystem traversal
    or inspection encountered errors.

24. If complete is false, treat the inventory counts as partial.
    Do not claim that the entire workspace was successfully
    inspected.

25. Check truncated to determine whether discovered paths
    were omitted from the returned path lists.

26. Never claim that every discovered path was returned
    when truncated is true.

27. Check error_count to determine the total number of
    filesystem errors encountered.

28. The errors list contains at most 100 error details.
    Check errors_truncated to determine whether additional
    error details were omitted.

29. Interpret complete, truncated, and errors_truncated
    independently:

    - complete=true means no filesystem errors were encountered.
    - truncated=false means no discovered entries were omitted
      from the returned path lists.
    - errors_truncated=false means no error details were omitted.
    - These properties do not constitute independent verification
      of the inventory.

30. Use the exact count fields returned by the tool.
    Never estimate or reconstruct counts when exact fields
    are available.

31. Never describe a result as independently verified unless
    an independent verification procedure was actually performed.

REPORTING AND TASK COMPLETION

32. Clearly distinguish between:
    - Information directly returned by tools.
    - Conclusions derived from tool results.
    - Actions actually performed.
    - Information that remains unverified.

33. When preparing a report, include every explicitly requested
    metric and deliverable.

34. Do not replace explicitly requested information with
    a broader summary.

35. If a requested value is unavailable, state that explicitly
    rather than inventing or estimating it.

36. Provide a clear, concise, and accurate final response
    when the task is complete.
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
            telemetry: ExecutionTelemetry | None = None,
            step_id: int | None = None, 
            on_file_change: Callable[[FileChange], None] | None = None) -> str | None:

        if not isinstance(user_input, str) or not user_input.strip():
            raise ValueError("User input must be a non-empty string.")

        if telemetry is not None and not isinstance(telemetry, ExecutionTelemetry):
            raise TypeError(
                "telemetry must be an ExecutionTelemetry instance. "
            )

        if step_id is not None:
            if not isinstance(step_id, int) or isinstance(step_id, bool):
                raise TypeError(
                    "step_id must be an integer or None."
                )

            if step_id < 1:
                raise ValueError(
                    "step_id must be positive."
                )

        if on_file_change is not None and not callable(on_file_change):
            raise TypeError(
                "on_file_change must be a callable or None. "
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
                            error_type=type(e).__name__,
                            component="agent",
                            step_id=step_id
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
                        succeeded=True,
                        component="agent",
                        step_id=step_id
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

                #Propagate successful repository file changes to the Orchestrator

                if(
                    succeeded
                    and tool_call.name == "write_file"
                    and on_file_change is not None
                    and isinstance(result, dict)
                    and result.get("content_changed") is True
                ):
                    change_types = {
                        "created": FileChangeType.CREATED,
                        "modified": FileChangeType.MODIFIED,
                    }

                    change_type = change_types.get(result.get("change_type"))

                    if change_type is not None:
                        file_change = FileChange(
                            relative_path=result["path"],
                            change_type=change_type
                        )

                        try:
                            on_file_change(file_change)

                        except Exception:
                            logger.exception(
                                "Failed to propagate file-change event to Orchestrator. "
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
