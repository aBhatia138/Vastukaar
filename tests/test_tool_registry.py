import pytest 
from jsonschema.exceptions import ValidationError

from src.tools.repository import RepositoryTools
from src.tools.registry import ToolRegistry

@pytest.fixture
def tool_registry(tmp_path):
    #Create a small temporary repo for testing
    (tmp_path / "README.md").write_text(
        "Vastukaar uses GroqProvider.",
        encoding="utf-8"
    )

    source_directory = tmp_path / "src"
    source_directory.mkdir()

    (source_directory / "main.py").write_text(
        "class GroqProvider:\n    pass\n",
        encoding="utf-8"
    )

    repository_tools = RepositoryTools(str(tmp_path))

    return ToolRegistry(repository_tools)

@pytest.fixture
def repository_tools(tmp_path):
    return RepositoryTools(str(tmp_path))

def test_registry_executes_list_directory(tool_registry: ToolRegistry):
    result = tool_registry.execute_tool(
        "list_directory",
        {}
    )

    assert {"name": "README.md", "type": "file"} in result

def test_registry_executes_read_files(tool_registry: ToolRegistry):
    result = tool_registry.execute_tool(
        "read_file",
        {"relative_path": "README.md"}
    )

    assert "Vastukaar uses GroqProvider." in result

def test_registry_executes_search_files(tool_registry: ToolRegistry):
    result = tool_registry.execute_tool(
        "search_files",
        {"query": "GroqProvider"}
    )

    assert len(result) == 2

def test_registry_rejects_unknown_tool(tool_registry: ToolRegistry):
    with pytest.raises(ValueError, match="Unknown tool"):
        tool_registry.execute_tool(
            "delete_all_files",
            {}
        )

def test_registry_rejects_missing_required_arguments(tool_registry: ToolRegistry):
    with pytest.raises(ValidationError) as exc_info:
        tool_registry.execute_tool("read_file", {})

    assert "'relative_path' is a required property" in str(exc_info.value)

def test_registry_rejects_additional_arguments(tool_registry: ToolRegistry):
    with pytest.raises(ValidationError):
        tool_registry.execute_tool(
            "read_file",
            {
                "relative_path": "README.md",
                "force": True
            }
        )

def test_registry_rejects_max_results_above_limit(tool_registry: ToolRegistry):
    with pytest.raises(ValidationError):
        tool_registry.execute_tool(
            "search_files",
            {
                "query": "GroqProvider",
                "max_results": 1000
            }
        )

def test_registry_rejects_non_dictionary_arguments(tool_registry: ToolRegistry):
    with pytest.raises(TypeError, match="dictionary"):
        tool_registry.execute_tool(
            "list_directory",
            ["README.md"]
        )

def test_registry_rejects_non_string_tool_name(tool_registry: ToolRegistry):
    with pytest.raises(TypeError, match="string"):
        tool_registry.execute_tool(
            123,
            {}
        )

def test_registry_execute_write_file(tool_registry):
    result = tool_registry.execute_tool(
        "write_file",
        {
            "relative_path": "new_file.py",
            "content": "print('Hello from Vastukaar')"
        }
    )

    assert result["success"] is True 
    assert result["path"] == "new_file.py"
    assert result["bytes_written"] == len("print('Hello from Vastukaar')"
                                          .encode("utf-8"))

    written_content = tool_registry.execute_tool(
        "read_file",
        {"relative_path": "new_file.py"}
    )

    assert written_content == "print('Hello from Vastukaar')"

def test_registry_rejects_missing_write_file_arguments(tool_registry):
    with pytest.raises(ValidationError):
        tool_registry.execute_tool(
            "write_file",
            {
                "relative_path": "new_file.py",
                "content": "print('Hello')",
                "force": True 
            }
        )


class TestInventoryWorkspace:

    def test_inventory_workspace_is_registered(
        self,
        repository_tools
    ):
        registry = ToolRegistry(repository_tools)

        assert "inventory_workspace" in registry._tool_functions
        assert "inventory_workspace" in registry._tool_schemas

    def test_inventory_workspace_executes_successfully(self, tmp_path):
        (tmp_path / "README.md").write_text(
            "Vastukaar test workspace",
            encoding="utf-8"
        )

        (tmp_path / "src").mkdir()

        (tmp_path / "src" / "main.py").write_text(
            "print('Hello')",
            encoding="utf-8"
        )

        repository_tools = RepositoryTools(str(tmp_path))
        registry = ToolRegistry(repository_tools)

        result = registry.execute_tool(
            tool_name="inventory_workspace",
            arguments={}
        )

        assert result["files"] == ["README.md", "src/main.py"]
        assert result["directories"] == ["src"]
        assert result["symlinks"] == []

        assert result["file_count"] == 2
        assert result["subdirectory_count"] == 1
        assert result["directory_count"] == 2
        assert result["symlink_count"] == 0
        assert result["total_entries"] == 4

        assert result["returned_entry_count"] == 3
        assert result["omitted_entry_count"] == 0

        assert result["complete"] is True
        assert result["truncated"] is False
        assert result["error_count"] == 0
        assert result["errors_truncated"] is False
        assert result["errors"] == []

    def test_inventory_workspace_uses_default_max_entries(
        self,
        tmp_path
    ):
        for index in range(205):
            (tmp_path / f"file_{index:03}.txt").write_text(
                "test",
                encoding="utf-8"
            )

        registry = ToolRegistry(
            RepositoryTools(str(tmp_path))
        )

        result = registry.execute_tool(
            "inventory_workspace",
            {}
        )

        assert result["file_count"] == 205
        assert result["returned_entry_count"] == 200
        assert result["omitted_entry_count"] == 5
        assert result["truncated"] is True

    def test_inventory_workspace_respects_custom_max_entries(
        self,
        tmp_path
    ):
        for index in range(5):
            (tmp_path / f"file_{index}.txt").write_text(
                "test",
                encoding="utf-8"
            )

        registry = ToolRegistry(
            RepositoryTools(str(tmp_path))
        )

        result = registry.execute_tool(
            "inventory_workspace",
            {"max_entries": 2}
        )

        assert result["file_count"] == 5
        assert result["returned_entry_count"] == 2
        assert result["omitted_entry_count"] == 3
        assert len(result["files"]) == 2
        assert result["truncated"] is True

    def test_inventory_workspace_rejects_unexpected_arguments(
        self,
        repository_tools
    ):
        registry = ToolRegistry(repository_tools)

        with pytest.raises(ValidationError):
            registry.execute_tool(
                tool_name="inventory_workspace",
                arguments={
                    "relative_path": "."
                }
            )

    def test_inventory_workspace_rejects_excessive_max_entries(
        self,
        repository_tools
    ):
        registry = ToolRegistry(repository_tools)

        with pytest.raises(ValidationError):
            registry.execute_tool(
                "inventory_workspace",
                {"max_entries": 1001}
            )

    def test_inventory_workspace_rejects_zero_max_entries(
        self,
        repository_tools
    ):
        registry = ToolRegistry(repository_tools)

        with pytest.raises(ValidationError):
            registry.execute_tool(
                "inventory_workspace",
                {"max_entries": 0}
            )

    def test_inventory_workspace_rejects_boolean_max_entries(
        self,
        repository_tools
    ):
        registry = ToolRegistry(repository_tools)

        with pytest.raises(ValidationError):
            registry.execute_tool(
                "inventory_workspace",
                {"max_entries": True}
            )

    def test_inventory_workspace_rejects_string_max_entries(
        self,
        repository_tools
    ):
        registry = ToolRegistry(repository_tools)

        with pytest.raises(ValidationError):
            registry.execute_tool(
                "inventory_workspace",
                {"max_entries": "100"}
            )

    def test_inventory_workspace_rejects_integral_float_max_entries(
        self,
        repository_tools
    ):
        registry = ToolRegistry(repository_tools)

        with pytest.raises(TypeError):
            registry.execute_tool(
                "inventory_workspace",
                {"max_entries": 100.0}
            )
