from src.tools.repository import RepositoryTools

def test_write_file_reports_created_file(tmp_path):
    repository = RepositoryTools(tmp_path)

    result = repository.write_file(
        relative_path="example.py",
        content="print('hello')\n",
    )

    assert result["success"] is True 
    assert result["change_type"] == "created"
    assert result["content_changed"] is True
    assert result["bytes_written"] == len(b"print('hello')\n")
    assert (tmp_path / "example.py").read_bytes() == b"print('hello')\n"

def test_write_file_reports_modified_file(tmp_path):
    repository = RepositoryTools(tmp_path)

    repository.write_file(
        relative_path="example.py",
        content="print('hello')\n",
    )

    result = repository.write_file(
        relative_path="example.py",
        content="print('goodbye')\n",
    )

    assert result["success"] is True 
    assert result["change_type"] =="modified"
    assert result["content_changed"] is True 
    assert result["bytes_written"] == len(b"print('goodbye')\n")
    assert (tmp_path / "example.py").read_bytes() == b"print('goodbye')\n"

def test_write_file_reports_unchanged_file(tmp_path):
    repository = RepositoryTools(tmp_path)

    content = "print('hello')\n"

    repository.write_file(
        relative_path="example.py",
        content=content,
    )

    result = repository.write_file(
        relative_path="example.py",
        content=content,
    )

    assert result["success"] is True 
    assert result["change_type"] == "unchanged"
    assert result["content_changed"] is False 
    assert result["bytes_written"] == 0

def test_unchanged_file_does_not_get_replaced(tmp_path, monkeypatch):
    repository = RepositoryTools(tmp_path)

    content = "print('hello')\n"

    repository.write_file(
        relative_path="example.py",
        content=content,
    )

    def unexpected_replace(*args, **kwargs):
        raise AssertionError(
            "os.replace should not be called for unchanged content. "
        )

    monkeypatch.setattr("src.tools.repository.os.replace", unexpected_replace)

    result = repository.write_file(
        relative_path="example.py",
        content=content,
    )

    assert result["change_type"] == "unchanged"

def test_write_file_preserves_utf8_content(tmp_path):
    repository = RepositoryTools(tmp_path)

    content = "print('こんにちは')\nprint('café')\n"

    repository.write_file(
        relative_path="example.py",
        content=content,
    )

    assert (tmp_path / "example.py").read_bytes() == content.encode("utf-8") 
