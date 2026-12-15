from pathlib import Path
import sys

from src.config import load_config
from src.llm.factory import createProvider
from src.tools.repository import RepositoryTools
from src.tools.registry import ToolRegistry
from src.agent.agent import Agent
from src.agent.planner import Planner
from src.agent.orchestrator import Orchestrator
from src.verification.snapshotter import WorkspaceSnapshotter

#Because this file is creating the orchestrator, it is said to contain 
#the composition root 
def create_orchestrator(workspace_root: Path) -> Orchestrator:

    #1. Load application configuration
    config = load_config()

    #2. Create the configured LLM Provider
    provider = createProvider(config)

    #3. Initialize repository tools for the selected workspace 
    repository_tools = RepositoryTools(workspace_root)

    #4. Register the available tools
    tool_registry = ToolRegistry(repository_tools)

    #5. Initialize the workspace snapshotter 
    snapshotter = WorkspaceSnapshotter(workspace_root)

    #6. Construct the agent
    agent = Agent(
        llm_provider=provider,
        tool_registry=tool_registry
    )

    #7. Construct the Planner
    planner = Planner(
        llm_provider=provider
    )

    #8. Construct the orchestrator
    orchestrator = Orchestrator(
        planner=planner,
        agent=agent,
        snapshotter=snapshotter,
        max_agent_calls=20
    )

    return orchestrator

def display_telemetry(telemetry: dict) -> None:
    """Display execution telemetry for the completed task."""

    print("\nEXECUTION TELEMETRY")
    print("-" * 55)

    # Overall execution duration
    total_duration = telemetry.get(
        "total_duration_seconds", 0.0
    )

    print("\nOVERALL EXECUTION")
    print(f"Total duration: {total_duration:.2f} seconds")

    # LLM request metrics
    print("\nLLM REQUEST METRICS")

    print(
        f"Total requests: "
        f"{telemetry.get('llm_request_count', 0)}"
    )

    print(
        f"Failed requests: "
        f"{telemetry.get('failed_llm_request_count', 0)}"
    )

    print(
        f"Total LLM latency: "
        f"{telemetry.get('total_llm_latency_seconds', 0.0):.2f} seconds"
    )

    print(
        f"Average LLM latency: "
        f"{telemetry.get('average_llm_latency_seconds', 0.0):.2f} seconds"
    )

    # Tool execution metrics
    print("\nTOOL EXECUTION METRICS")

    print(
        f"Total tool calls: "
        f"{telemetry.get('tool_call_count', 0)}"
    )

    print(
        f"Failed tool calls: "
        f"{telemetry.get('failed_tool_call_count', 0)}"
    )

    print(
        f"Repeated tool calls: "
        f"{telemetry.get('repeated_tool_call_count', 0)}"
    )

    print(
        f"Total tool execution time: "
        f"{telemetry.get('total_tool_duration_seconds', 0.0):.2f} seconds"
    )

    # Context metrics
    print("\nCONTEXT METRICS")

    print(
        f"Maximum context size: "
        f"{telemetry.get('max_context_size_bytes', 0):,} bytes"
    )

    # Per-tool breakdown
    print("\nTOOL USAGE BREAKDOWN")

    tool_usage = telemetry.get("tool_calls_by_name", {})

    if tool_usage:
        for tool_name, count in sorted(tool_usage.items()):
            print(f"{tool_name}: {count}")
    else:
        print("No tool calls recorded.")

    print("-" * 55)

def main():
    print("=" * 55)
    print("                 VASTUKAAR")
    print("       Autonomous Software Engineering Agent")
    print("=" * 55)

    # Select the repository workspace.
    if len(sys.argv) > 1:
        workspace_root = Path(sys.argv[1]).expanduser().resolve()
    else:
        workspace_root = Path.cwd().resolve()

    if not workspace_root.exists():
        raise FileNotFoundError(
            f"Workspace does not exist: {workspace_root}"
        )

    if not workspace_root.is_dir():
        raise NotADirectoryError(
            f"Workspace is not a directory: {workspace_root}"
        )

    print(f"\nWorkspace: {workspace_root}")

    # Construct the Orchestrator and its dependencies.
    orchestrator = create_orchestrator(workspace_root)

    # Accept a task from the user.
    user_input = input(
        "\nWhat would you like Vastukaar to do?: "
    ).strip()

    if not user_input:
        raise ValueError("Please provide a task.")

    print("\nVastukaar is planning and executing your task...\n")

    # Execute the complete task lifecycle.
    result = orchestrator.run(user_input)

    # Display the final outcome.
    print("=" * 55)
    print("             VASTUKAAR'S REPORT")
    print("=" * 55)

    print(f"\nGoal: {result.goal}")
    print(f"Status: {result.status.value}")

    print(f"\n{result.message}")

    print("\nSTEP-BY-STEP EXECUTION")
    print("-" * 55)

    for step in result.plan.steps:
        print(f"\nStep {step.id}: {step.description}")
        print(f"Status: {step.status.value}")

    print("\nEXECUTION HISTORY")
    print("-" * 55)

    if not result.step_results:
        print("No execution attempts were recorded. ")

    for entry in result.step_results:
        print(f"\nStep ID: {entry.step_id}")
        print(f"Attempt: {entry.attempt_number}")
        print(f"Execution status: {entry.execution_status.value}")
        print(f"Verification status: {entry.verification_status.value}")

        if entry.message:
            print(f"Message: {entry.message}")

        if entry.agent_response:
            print(f"Agent response: {entry.agent_response}")

        if entry.error:
            print(f"Error: {entry.error}")

    display_telemetry(result.telemetry_summary)

    print("\n" + "=" * 55)


if __name__ == "__main__":
    main()

