import copy
import json 
import pytest 

from src.agent.results import FileChangeType, FileChange

from src.tools.registry import ToolRegistry
from src.tools.repository import RepositoryTools

from src.llm.models import LLMResponse, ToolCall
from src.agent.agent import Agent, AgentExecutionLimitError

class FakeLLMProvider:

    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def generate(self, messages, tools=None):
        #Save a snapshot of the conversation at this point
        self.calls.append({
            "messages": copy.deepcopy(messages),
            "tools": tools
        })

        if not self.responses:
            raise RuntimeError("No more fake LLM responses available. ")

        return self.responses.pop(0)

class FakeToolRegistry:

    def __init__(self, results=None, errors=None):
        self.results = results or {}
        self.errors = errors or {}
        self.executed_calls = []

    def execute_tool(self, tool_name, arguments):
        self.executed_calls.append({
            "tool_name": tool_name,
            "arguments": arguments
        })

        if tool_name in self.errors:
            raise self.errors[tool_name]

        if tool_name not in self.results:
            raise ValueError(
                f"Unknown tool: {tool_name}"
            )

        return self.results[tool_name]


def test_agent_returns_final_response():

    provider = FakeLLMProvider([
        LLMResponse(
            content="Hello I am Vastukaar. ",
            tool_calls=[]
        )
    ])

    registry = FakeToolRegistry()

    agent = Agent(provider, registry)

    result = agent.run("Introduce yourself. ")

    assert result == "Hello I am Vastukaar. "
    assert len(provider.calls) == 1
    assert len(registry.executed_calls) == 0

def test_agent_executes_one_tool_call():

    provider = FakeLLMProvider([
        LLMResponse(
            content=None,
            tool_calls = [
                ToolCall(
                    id="call_001",
                    name="search_files",
                    arguments={"query": "GroqProvider"}
                )
            ]
        ),
        LLMResponse(
            content="GroqProvider was found in main.py. ",
            tool_calls=[]
        )
    ])

    registry = FakeToolRegistry(
        results={
            "search_files": [
                {
                    "file": "main.py",
                    "line": 10,
                    "content": "class GroqProvider:"
                }
            ]
        }
    )

    agent = Agent(provider, registry)

    result = agent.run("find GroqProvider.")

    assert result == "GroqProvider was found in main.py. "

    assert len(registry.executed_calls) == 1

    #Verify that the tool result was returned to the LLM
    second_request_messages = provider.calls[1]["messages"]

    assert second_request_messages[-1]["role"] == "tool"
    assert second_request_messages[-1]["tool_call_id"] == "call_001"
    assert "GroqProvider" in second_request_messages[-1]["content"]

def test_agent_executes_multiple_tool_calls():

    provider = FakeLLMProvider([
        LLMResponse(
            content=None,
            tool_calls=[
                ToolCall(
                    id="call_001",
                    name="search_files",
                    arguments={"query":"GroqProvider"}
                ),
                ToolCall(
                    id="call_002",
                    name="read_file",
                    arguments={"relative_path": "main.py"}
                )
            ]
        ),
        LLMResponse(
            content="I searched for and read the relevant file. ",
            tool_calls=[]
        )
    ])

    registry = FakeToolRegistry(
        results={
            "search_files": [{"file": "main.py"}],
            "read_file": "class GroqProvider:\n   pass"
        }
    )

    agent = Agent(provider, registry)

    result = agent.run("Find and inspect GroqProvider.")

    assert result == "I searched for and read the relevant file. "
    assert len(registry.executed_calls) == 2

    tool_messages = [
        message 
        for message in provider.calls[1]["messages"]
        if message["role"] == "tool"
    ]

    assert len(tool_messages) == 2
    assert tool_messages[0]["tool_call_id"] == "call_001"
    assert tool_messages[1]["tool_call_id"] == "call_002"

def test_agent_supports_multiple_iterations():

    provider = FakeLLMProvider([
        LLMResponse(
            content=None,
            tool_calls=[
                ToolCall(
                    id="call_001",
                    name="search_files",
                    arguments={"query": "GroqProvider"}
                )
            ]
        ),
        LLMResponse(
            content=None,
            tool_calls=[
                ToolCall(
                    id="call_002",
                    name="read_file",
                    arguments={"relative_path": "main.py"}
                )
            ]
        ),
        LLMResponse(
            content="The GroqProvider class is defined in main.py. ",
            tool_calls=[]
        )
    ])

    registry = FakeToolRegistry(
        results={
            "search_files": [{"file": "main.py"}],
            "read_file": "class GroqProvider:\n  pass"
        }
    )

    agent = Agent(provider, registry)

    result = agent.run("Find and explain groqProvider. ")

    assert result == "The GroqProvider class is defined in main.py. "
    assert len(provider.calls) == 3
    assert len(registry.executed_calls) == 2

def test_agent_returns_tool_execution_errors_to_llm():

    provider = FakeLLMProvider([
        LLMResponse(
            content=None,
            tool_calls=[
                ToolCall(
                    id="call_001",
                    name="read_file",
                    arguments={"relative_path": "missing.py"}
                )
            ]
        ),
        LLMResponse(
            content="The requested file does not exist. ",
            tool_calls=[]
        )
    ])

    registry = FakeToolRegistry(
        errors={
            "read_file": FileNotFoundError(
                "File not found. "
            )
        }
    )

    agent = Agent(provider, registry)
    result = agent.run("Read missing.py. ")

    assert result == "The requested file does not exist. "

    second_request_messages = provider.calls[1]["messages"]
    tool_result = second_request_messages[-1]

    assert tool_result["role"] == "tool"
    assert "FileNotFoundError" in tool_result["content"]
    assert "File not found. " in tool_result["content"]

def test_agent_rejects_empty_user_input():

    provider = FakeLLMProvider([])
    registry = FakeToolRegistry()

    agent = Agent(provider, registry)

    with pytest.raises(ValueError, match="non-empty"):
        agent.run("    ")

    assert len(provider.calls) == 0

def test_agent_rejects_invalid_iterations_limit():

    provider = FakeLLMProvider([])
    registry = FakeToolRegistry()

    with pytest.raises(ValueError, match="at least 1"):
        Agent(provider, registry, max_iterations=0)

    with pytest.raises(TypeError, match="integer"):
        Agent(provider, registry, max_iterations=1.5)

def test_agent_stops_when_iterations_limit_is_exceeded():

    provider = FakeLLMProvider([
        LLMResponse(
            content=None,
            tool_calls=[
                ToolCall(
                    id="call_001",
                    name="search_files",
                    arguments={"query": "first"}
                )
            ]
        ),
        LLMResponse(
            content=None,
            tool_calls=[
                ToolCall(
                    id="call_002",
                    name="search_files",
                    arguments={"query": "second"}
                )
            ]
        )
    ])

    registry = FakeToolRegistry(
        results={"search_files": []}
    )

    agent = Agent(
        provider,
        registry,
        max_iterations=2
    )

    with pytest.raises(AgentExecutionLimitError, match="maximum of 2"):
        agent.run("Keep searching")

    assert len(provider.calls) == 2
    assert len(registry.executed_calls) == 2

def test_agent_uses_inventory_workspace_tool(tmp_path):

    # Arrange: create a small workspace
    (tmp_path / "README.md").write_text(
        "Vastukaar integration test",
        encoding="utf-8"
    )

    (tmp_path / "src").mkdir()

    (tmp_path / "src" / "main.py").write_text(
        "print('Hello Vastukaar')",
        encoding="utf-8"
    )

    # Use the real repository tools and registry
    repository_tools = RepositoryTools(str(tmp_path))
    tool_registry = ToolRegistry(repository_tools)

    # Simulate the LLM requesting the inventory tool,
    # followed by a final response.
    provider = FakeLLMProvider([
        LLMResponse(
            content=None,
            tool_calls=[
                ToolCall(
                    id="call_inventory_001",
                    name="inventory_workspace",
                    arguments={}
                )
            ]
        ),
        LLMResponse(
            content="The workspace contains two files and one subdirectory.",
            tool_calls=[]
        )
    ])

    agent = Agent(
        llm_provider=provider,
        tool_registry=tool_registry
    )

    # Act
    result = agent.run("Inventory this workspace.")

    # Assert: Agent returned the final LLM response
    assert result == (
        "The workspace contains two files and one subdirectory."
    )

    # Assert: the tool result was returned to the LLM
    second_request_messages = provider.calls[1]["messages"]

    tool_messages = [
        message
        for message in second_request_messages
        if message.get("role") == "tool"
    ]

    assert len(tool_messages) == 1

    tool_message = tool_messages[0]

    assert tool_message["tool_call_id"] == "call_inventory_001"

    inventory_result = json.loads(tool_message["content"])

    assert inventory_result["files"] == [
        "README.md",
        "src/main.py"
    ]

    assert inventory_result["directories"] == ["src"]
    assert inventory_result["file_count"] == 2
    assert inventory_result["subdirectory_count"] == 1
    assert inventory_result["directory_count"] == 2
    assert inventory_result["complete"] is True

def test_agent_uses_bounded_inventory_workspace_tool(tmp_path):

    for index in range(5):
        (tmp_path / f"file_{index}.txt").write_text(
            f"Test file {index}",
            encoding="utf-8"
        )

    repository_tools = RepositoryTools(str(tmp_path))
    tool_registry = ToolRegistry(repository_tools)

    provider = FakeLLMProvider([
        LLMResponse(
            content=None,
            tool_calls=[
                ToolCall(
                    id="call_inventory_002",
                    name="inventory_workspace",
                    arguments={"max_entries": 2}
                )
            ]
        ),
        LLMResponse(
            content=(
                "The workspace contains five files. "
                "Two paths were returned and three were omitted. "
            ),
            tool_calls = []
        )
    ])

    agent = Agent(
        llm_provider=provider,
        tool_registry=tool_registry 
    )

    result = agent.run("Inventory this workspace. ")

    assert result == (
        "The workspace contains five files. "
        "Two paths were returned and three were omitted. "
    )

    second_request_messages = provider.calls[1]["messages"]

    tool_messages = [
        message
        for message in second_request_messages
        if message.get("role") == "tool"
    ]

    assert len(tool_messages) == 1

    tool_message = tool_messages[0]

    assert tool_message["tool_call_id"] == "call_inventory_002"

    # Deserialize the actual inventory returned by the tool

    inventory_result = json.loads(tool_message["content"])

    # Verify exact counts and bounded output
    assert inventory_result["file_count"] == 5
    assert inventory_result["returned_entry_count"] == 2
    assert inventory_result["omitted_entry_count"] == 3

    assert len(inventory_result["files"]) == 2

    assert inventory_result["truncated"] is True
    assert inventory_result["complete"] is True
    assert inventory_result["errors"] == []


def test_agent_system_prompt_enforces_scope_fidelity():
    provider = FakeLLMProvider([
        LLMResponse(
            content="Task completed.",
            tool_calls=[]
        )
    ])

    agent = Agent(
        llm_provider=provider,
        tool_registry=FakeToolRegistry()
    )

    agent.run("Inventory this workspace.")

    system_prompt = provider.calls[0]["messages"][0]["content"]

    assert "authoritative" in system_prompt
    assert "Do not silently introduce additional requirements" in system_prompt
    assert "Do not omit any explicitly requested deliverable" in system_prompt
    assert "minimum number of tool calls" in system_prompt
    assert "Do not repeat a successful tool call" in system_prompt
    assert "symlink_count" in system_prompt
    assert "excluded from" in system_prompt
    assert "total_entries" in system_prompt

@pytest.mark.parametrize(
    ("change_type", "expected_type"),
    [
        ("created", FileChangeType.CREATED),
        ("modified", FileChangeType.MODIFIED)
    ],
)

#Testing successsfult file creation and modification
def test_agent_propagates_successfule_file_changes(
    change_type,
    expected_type
):
    provider = FakeLLMProvider([
        LLMResponse(
            content=None,
            tool_calls=[
                ToolCall(
                    id="call_001",
                    name="write_file",
                    arguments={
                        "relative_path": "src/main.py",
                        "content": "print('hello')",
                    },
                )
            ], 
        ),
        LLMResponse(
            content="File updated successfully. ",
            tool_calls=[],
        ), 
    ])

    registry=FakeToolRegistry(
        results={
            "write_file": {
                "path": "src/main.py",
                "bytes_written": 14,
                "change_type": change_type,
                "content_changed": True,
                "success": True,
            }
        }
    )

    agent = Agent(provider, registry)

    file_changes = []

    result = agent.run(
        "create or update src/main.py.",
        on_file_change=file_changes.append,
    )

    assert result == "File updated successfully. "
    assert len(file_changes) == 1
    assert file_changes[0] == FileChange(
        relative_path="src/main.py",
        change_type=expected_type
    )

#Testing that unchanged files do not trigger callback 
def test_agent_does_not_propagate_unchanged_file_writes():

    provider = FakeLLMProvider([
        LLMResponse(
            content=None,
            tool_calls=[
                ToolCall(
                    id="call_001",
                    name="write_file",
                    arguments={
                        "relative_path": "README.md",
                        "content": "# Vastukaar",
                    },
                )
            ],
        ),
        LLMResponse(
            content="No changes were necessary. ",
            tool_calls=[],
        )
    ])

    registry = FakeToolRegistry(
        results={
            "write_file": {
                "path": "README.md",
                "bytes_written": 0,
                "change_type": "unchanged",
                "content_changed": False,
                "success": True,
            }
        }
    )

    agent = Agent(provider, registry)

    file_changes = []

    result = agent.run(
        "Update README.md",
        on_file_change=file_changes.append,
    )

    assert result == "No changes were necessary. "
    assert file_changes == []

#Testing that failed writes trigger callbacks
def test_agent_does_not_propagate_failed_file_writes():

    provider = FakeLLMProvider([
        LLMResponse(
            content=None,
            tool_calls=[
                ToolCall(
                    id="call_001",
                    name="write_file",
                    arguments={
                        "relative_path": "src/main.py",
                        "content": "print('hello')",
                    },
                )
            ],
        ),
        LLMResponse(
            content="The file could not be written.",
            tool_calls=[],
        ),
    ])

    registry = FakeToolRegistry(
        errors={
            "write_file": PermissionError("Write permission denied.")
        }
    )

    agent = Agent(provider, registry)

    file_changes = []

    result = agent.run(
        "Update src/main.py.",
        on_file_change=file_changes.append,
    )

    assert result == "The file could not be written."
    assert file_changes == []

#Testing that other tools do not trigger file-change callbacks
def test_agent_does_not_propagate_non_write_tool_calls():

    provider = FakeLLMProvider([
        LLMResponse(
            content=None,
            tool_calls=[
                ToolCall(
                    id="call_001",
                    name="read_file",
                    arguments={"relative_path": "main.py"},
                )
            ],
        ),
        LLMResponse(
            content="File inspected.",
            tool_calls=[],
        ),
    ])

    registry = FakeToolRegistry(
        results={
            "read_file": "print('hello')"
        }
    )

    agent = Agent(provider, registry)

    file_changes = []

    result = agent.run(
        "Read main.py.",
        on_file_change=file_changes.append,
    )

    assert result == "File inspected."
    assert file_changes == []

#Testing that callback exceptions do not break tool execution
def test_agent_handles_file_change_callback_failure(caplog):

    provider = FakeLLMProvider([
        LLMResponse(
            content=None,
            tool_calls=[
                ToolCall(
                    id="call_001",
                    name="write_file",
                    arguments={
                        "relative_path": "src/main.py",
                        "content": "print('hello')",
                    },
                )
            ],
        ),
        LLMResponse(
            content="File updated successfully.",
            tool_calls=[],
        ),
    ])

    registry = FakeToolRegistry(
        results={
            "write_file": {
                "path": "src/main.py",
                "bytes_written": 14,
                "change_type": "created",
                "content_changed": True,
                "success": True,
            }
        }
    )

    agent = Agent(provider, registry)

    received_changes = []

    def failing_callback(change):
        received_changes.append(change)
        raise RuntimeError("Callback failed.")

    result = agent.run(
        "Create src/main.py.",
        on_file_change=failing_callback,
    )

    assert result == "File updated successfully."

    assert received_changes == [
        FileChange(
            relative_path="src/main.py",
            change_type=FileChangeType.CREATED,
        )
    ]

    assert len(registry.executed_calls) == 1

    assert "Failed to propagate file-change event" in caplog.text

    # The original tool result must still reach the LLM.
    tool_message = provider.calls[1]["messages"][-1]

    assert tool_message["role"] == "tool"
    assert tool_message["tool_call_id"] == "call_001"