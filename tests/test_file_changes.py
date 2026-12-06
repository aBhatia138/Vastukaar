import pytest

from src.agent.results import FileChange, FileChangeType


def test_file_change_creation():
    change = FileChange(
        relative_path="src/calculator.py",
        change_type=FileChangeType.CREATED,
    )

    assert change.relative_path == "src/calculator.py"
    assert change.change_type == FileChangeType.CREATED


def test_file_change_accepts_modified_type():
    change = FileChange(
        relative_path="src/main.py",
        change_type=FileChangeType.MODIFIED,
    )

    assert change.change_type == FileChangeType.MODIFIED


def test_file_change_rejects_empty_path():
    with pytest.raises(ValueError):
        FileChange(
            relative_path=" ",
            change_type=FileChangeType.CREATED,
        )


def test_file_change_rejects_absolute_path():
    with pytest.raises(ValueError):
        FileChange(
            relative_path="/src/main.py",
            change_type=FileChangeType.CREATED,
        )


def test_file_change_rejects_parent_traversal():
    with pytest.raises(ValueError):
        FileChange(
            relative_path="../outside.py",
            change_type=FileChangeType.MODIFIED,
        )


def test_file_change_rejects_backslashes():
    with pytest.raises(ValueError):
        FileChange(
            relative_path="src\\main.py",
            change_type=FileChangeType.MODIFIED,
        )


def test_file_change_rejects_invalid_change_type():
    with pytest.raises(TypeError):
        FileChange(
            relative_path="src/main.py",
            change_type="created",
        )


def test_file_change_is_immutable():
    change = FileChange(
        relative_path="src/main.py",
        change_type=FileChangeType.MODIFIED,
    )

    with pytest.raises(AttributeError):
        change.relative_path = "src/other.py"