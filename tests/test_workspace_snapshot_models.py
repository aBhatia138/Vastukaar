import pytest 

from src.verification.models import (
    FileEntryType,
    FileSnapshot,
    FingerprintType,
    WorkspaceDiff,
    WorkspaceSnapshot
)

VALID_HASH = "a" * 64 

def make_file(path="src/main.py"):
    return FileSnapshot(
        relative_path=path,
        entry_type=FileEntryType.FILE,
        fingerprint=VALID_HASH,
        fingerprint_type=FingerprintType.SHA256
    )

#FileSnapshot tests 
def test_valid_regular_file():
    entry = make_file()

    assert entry.relative_path == "src/main.py"
    assert entry.entry_type == FileEntryType.FILE

def test_valid_symlink():
    entry = FileSnapshot(
        relative_path="src/current",
        entry_type=FileEntryType.SYMLINK,
        link_target="releases/v1",
    )

    assert entry.link_target == "releases/v1"
    assert entry.fingerprint is None 

@pytest.mark.parametrize("path", 
["", "/absolute/file.py", "../outside.py", "src\\main.py", "C:/main.py"])
def test_rejects_unsafe_paths(path):
    with pytest.raises(ValueError):
        make_file(path)

def test_rejects_invalid_fingerprint():
    with pytest.raises(ValueError):
        FileSnapshot(
            relative_path="main.py",
            entry_type=FileEntryType.FILE,
            fingerprint="invalid",
            fingerprint_type=FingerprintType.SHA256,
        )


def test_rejects_regular_file_without_fingerprint_type():
    with pytest.raises(ValueError):
        FileSnapshot(
            relative_path="main.py",
            entry_type=FileEntryType.FILE,
            fingerprint=VALID_HASH,
        )


def test_rejects_symlink_with_fingerprint():
    with pytest.raises(ValueError):
        FileSnapshot(
            relative_path="link",
            entry_type=FileEntryType.SYMLINK,
            fingerprint=VALID_HASH,
            fingerprint_type=FingerprintType.SHA256,
            link_target="target",
        )


# WorkspaceSnapshot tests

def test_valid_complete_snapshot():
    snapshot = WorkspaceSnapshot(
        entries={"src/main.py": make_file()},
        complete=True,
    )

    assert snapshot.complete is True
    assert "src/main.py" in snapshot.entries


def test_incomplete_snapshot_can_contain_errors():
    snapshot = WorkspaceSnapshot(
        entries={},
        complete=False,
        errors=("Could not inspect src/main.py",),
    )

    assert snapshot.complete is False
    assert len(snapshot.errors) == 1


def test_complete_snapshot_rejects_errors():
    with pytest.raises(ValueError):
        WorkspaceSnapshot(
            entries={},
            complete=True,
            errors=("Inspection failed",),
        )


def test_snapshot_rejects_mismatched_mapping_key():
    with pytest.raises(ValueError):
        WorkspaceSnapshot(
            entries={"other.py": make_file("main.py")},
            complete=True,
        )


def test_snapshot_entries_are_immutable():
    snapshot = WorkspaceSnapshot(
        entries={"main.py": make_file("main.py")},
        complete=True,
    )

    with pytest.raises(TypeError):
        snapshot.entries["other.py"] = make_file("other.py")


# WorkspaceDiff tests

def test_valid_workspace_diff():
    diff = WorkspaceDiff(
        created=("new.py",),
        modified=("existing.py",),
        deleted=("old.py",),
    )

    assert diff.created == ("new.py",)
    assert diff.modified == ("existing.py",)
    assert diff.deleted == ("old.py",)


def test_empty_diff_is_valid():
    diff = WorkspaceDiff()

    assert diff.created == ()
    assert diff.modified == ()
    assert diff.deleted == ()


def test_diff_rejects_duplicate_paths():
    with pytest.raises(ValueError):
        WorkspaceDiff(created=("main.py", "main.py"))


def test_diff_rejects_path_in_multiple_categories():
    with pytest.raises(ValueError):
        WorkspaceDiff(
            created=("main.py",),
            deleted=("main.py",),
        )


def test_diff_rejects_unsafe_paths():
    with pytest.raises(ValueError):
        WorkspaceDiff(created=("../outside.py",))

