import pytest

from src.tools.repository import RepositoryTools

@pytest.fixture
def repository_tools(tmp_path):
    return RepositoryTools(str(tmp_path))

def test_read_file_rejects_env_file(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "GROQ_API_KEY=secret-value",
        encoding="utf-8"
    )

    tools = RepositoryTools(str(tmp_path))

    with pytest.raises(PermissionError):
        tools.read_file(".env")

def test_read_file_rejects_production_env_file(tmp_path):
    env_file = tmp_path / ".env.production"
    #It should be noted that .env.production is not present in the workspace 
    #the time this is written. This is a future check.

    env_file.write_text(
        "DATABASE_PASSWORD=secret-value",
        encoding="utf-8"
    )

    tools = RepositoryTools(str(tmp_path))

    with pytest.raises(PermissionError):
        tools.read_file(".env.production")

def test_read_file_allows_env_example(tmp_path):
    env_file = tmp_path / ".env.example"
    env_file.write_text(
        "GROQ_API_KEY=your-api-key-here",
        encoding="utf-8"
    )

    tools = RepositoryTools(str(tmp_path))

    result = tools.read_file(".env.example")

    assert result == "GROQ_API_KEY=your-api-key-here"

def test_read_file_rejects_private_key_files(tmp_path):
    key_file = tmp_path / "id_rsa"
    key_file.write_text(
        "PRIVATE KEY CONTENT",
        encoding="utf-8"
    )

    tools = RepositoryTools(str(tmp_path))

    with pytest.raises(PermissionError):
        tools.read_file("id_rsa")

def test_read_files_rejects_key_extension(tmp_path):
    key_file = tmp_path / "server.key"
    key_file.write_text(
        "PRIVATE KEY CONTENT",
        encoding="utf-8"
    )

    tools = RepositoryTools(str(tmp_path))

    with pytest.raises(PermissionError):
        tools.read_file("server.key")

def test_search_files_excludes_sensitive_files(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "GROQ_API_KEY=secret-value",
        encoding="utf-8"
    )

    source_file = tmp_path / "main.py"
    source_file.write_text(
        "class GroqProvider:\n   pass\n",
        encoding="utf-8"
    )

    tools = RepositoryTools(str(tmp_path))

    results = tools.search_files("GROQ_API_KEY")

    assert results == []

def test_list_directory_excludes_generated_directories(tmp_path):
    generated_directories = [
        ".git",
        ".venv",
        "__pycache__",
        ".pytest_cache",
        "node_modules"
    ]

    for directory in generated_directories:
        (tmp_path / directory).mkdir()

    (tmp_path / "main.py").write_text(
        "print('Hello')",
        encoding="utf-8"
    )

    tools = RepositoryTools(str(tmp_path))

    results = tools.list_directory()

    names = {entry["name"] for entry in results}

    assert names == {"main.py"}

def test_search_files_rejects_excluded_directory_as_root(tmp_path):
    venv_directory = tmp_path / ".venv"
    venv_directory.mkdir()

    (venv_directory / "package.py").write_text(
        "target\n",
        encoding="utf-8"
    )

    tools = RepositoryTools(str(tmp_path))

    with pytest.raises(PermissionError):
        tools.search_files(
            "target",
            relative_path=".venv"
        )

def test_search_files_finds_matching_text(tmp_path):
    source_file = tmp_path / "main.py"
    source_file.write_text(
        "import os\nclass GroqProvider:\n    pass\n",
        encoding="utf-8"
    )

    tools = RepositoryTools(str(tmp_path))

    results = tools.search_files("GroqProvider")

    assert len(results) == 1
    assert results[0]["file"] == "main.py"
    assert results[0]["line_number"] == 2
    assert "GroqProvider" in results[0]["line"]

def test_search_files_respects_max_results(tmp_path):
    source_file = tmp_path / "main.py"
    source_file.write_text(
        "target\n"
        "target\n"
        "target\n",
        encoding="utf-8"
    )

    tools = RepositoryTools(str(tmp_path))

    results = tools.search_files("target", max_results=2)

    assert len(results) == 2

def test_search_files_rejects_empty_query(tmp_path):
    tools = RepositoryTools(str(tmp_path))

    with pytest.raises(ValueError):
        tools.search_files("")

def test_search_files_excludes_generated_directories(tmp_path):
    source_file = tmp_path / ".venv" / "package.py"
    source_file.parent.mkdir()
    source_file.write_text("target\n", encoding="utf-8")

    tools = RepositoryTools(str(tmp_path))

    results = tools.search_files("target")

    assert results == []

class TestWriteFile:

    def test_write_new_file(self, repository_tools):
        result = repository_tools.write_file(
            relative_path="new_file.py",
            content="print('Hello World')"
        )

        assert result["success"] is True 
        assert result["path"] == "new_file.py"
        assert result["bytes_written"] == len(
            "print('Hello World')".encode("utf-8")
        ) 

        assert repository_tools.read_file("new_file.py") == (
            "print('Hello World')"
        )

    def test_overwrite_existing_file(self, repository_tools):
        repository_tools.write_file(
            relative_path="existing.py",
            content="old content"
        )

        repository_tools.write_file(
            relative_path="existing.py",
            content="new content"
        )

        assert repository_tools.read_file("existing.py") == "new content"

    def test_write_unicode_content(self, repository_tools):
        content = "Vastukaar – café – नमस्ते – 日本語"

        repository_tools.write_file(
            relative_path="unicode.txt",
            content=content
        )

        assert repository_tools.read_file("unicode.txt") == content

    def test_write_empty_content(self, repository_tools):
        repository_tools.write_file(
            relative_path="empty.txt",
            content=""
        )

        assert repository_tools.read_file("empty.txt") == ""

    def test_reject_path_outside_workspace(self, repository_tools):
        with pytest.raises(PermissionError):
            repository_tools.write_file(
                relative_path="../outside.txt",
                content="malicious content"
            )

    @pytest.mark.parametrize(
        "relative_path",
        [
            ".env",
            ".env.production",
            "credentials",
            "id_rsa",
            "private.key",
            "certificate.p12",
            "certificate.pfx",
        ]
    )

    def test_reject_sensitive_files(
        self,
        repository_tools,
        relative_path
    ):
        with pytest.raises(PermissionError):
            repository_tools.write_file(
                relative_path=relative_path,
                content="sensitive content"
            )

    def test_reject_excluded_directory(self, repository_tools):
        with pytest.raises(PermissionError):
            repository_tools.write_file(
                relative_path=".venv/config.py",
                content="restricted"
            )

    def test_reject_directory_as_file(self, repository_tools):
        with pytest.raises(IsADirectoryError):
            repository_tools.write_file(
                relative_path=".",
                content="invalid"
            )

    def test_reject_nonexistent_parent_directory(
        self,
        repository_tools
    ):
        with pytest.raises(FileNotFoundError):
            repository_tools.write_file(
                relative_path="missing/file.py",
                content="print('test')"
            )

    @pytest.mark.parametrize(
        "content",
        [
            None,
            123,
            ["invalid"],
            {"invalid": "content"},
        ]
    )

    def test_reject_non_string_content(
        self,
        repository_tools,
        content
    ):
        with pytest.raises(TypeError):
            repository_tools.write_file(
                relative_path="invalid.txt",
                content=content
            )

    def test_reject_empty_path(self, repository_tools):
        with pytest.raises(ValueError):
            repository_tools.write_file(
                relative_path="",
                content="invalid"
            )

    def test_reject_parent_directory_traversal(self, repository_tools):
        with pytest.raises(PermissionError):
            repository_tools.write_file(
                relative_path="../outside.txt",
                content="restricted"
            )

    def test_reject_absolute_path(self, repository_tools, tmp_path):
        with pytest.raises(PermissionError):
            repository_tools.write_file(
                relative_path=str(tmp_path / "outside.txt"),
                content="restricted"
            )

    def test_write_does_not_overwrite_existing_temp_file(
    self,
    repository_tools
):
        temporary_file = (
            repository_tools.workspace_root / ".main.py.tmp"
        )
        temporary_file.write_text(
            "important existing content",
            encoding="utf-8"
        )

        repository_tools.write_file(
            relative_path="main.py",
            content="print('Hello')"
        )

        assert temporary_file.read_text(encoding="utf-8") == (
            "important existing content"
        )

        assert repository_tools.read_file("main.py") == (
            "print('Hello')"
        )

    def test_reject_internal_symlink(self, repository_tools):
        original_file = repository_tools.workspace_root / "original.py"
        original_file.write_text("original", encoding="utf-8")

        symlink = repository_tools.workspace_root / "linked.py"

        try:
            symlink.symlink_to(original_file)
        except (OSError, NotImplementedError):
            pytest.skip("Symlink creation is not supported.")

        with pytest.raises(PermissionError):
            repository_tools.write_file(
                relative_path="linked.py",
                content="modified"
            )

        assert original_file.read_text(encoding="utf-8") == "original"


def test_reject_symlink_pointing_outside_workspace(
    repository_tools,
    tmp_path
):
    outside_file = tmp_path.parent / "outside.txt"
    outside_file.write_text("original content", encoding="utf-8")

    symlink = repository_tools.workspace_root / "outside_link.txt"

    try:
        symlink.symlink_to(outside_file)

    except (OSError, NotImplementedError):
        pytest.skip("Symlink creation is not supported.")

    with pytest.raises(PermissionError):
        repository_tools.write_file(
            relative_path="outside_link.txt",
            content="modified content"
        )

    assert outside_file.read_text(encoding="utf-8") == "original content"
