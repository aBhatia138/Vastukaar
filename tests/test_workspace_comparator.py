import pytest 

from src.verification.comparator import (
    IncompleteSnapshotError,
    compare_snapshots
)

from src.verification.models import (
    FileEntryType,
    FileSnapshot,
    FingerprintType,
    WorkspaceSnapshot
)

def make_file(path: str, fingerprint: str) -> FileSnapshot:
    return FileSnapshot(
        relative_path=path,
        entry_type=FileEntryType.FILE,
        fingerprint=fingerprint * 64 ,
        fingerprint_type=FingerprintType.SHA256
    )

def make_symlink(path: str, target: str) -> FileSnapshot:
    return FileSnapshot(
        relative_path=path,
        entry_type=FileEntryType.SYMLINK,
        link_target=target 
    )

def make_snapshot(*entries: FileSnapshot) -> WorkspaceSnapshot:
    return WorkspaceSnapshot(
        entries={entry.relative_path: entry for entry in entries},
        complete=True
    )

def test_detects_created_files():
    baseline = make_snapshot(
        make_file("main.py", "a")
    )

    final = make_snapshot(
        make_file("main.py", "a"),
        make_file("utils.py", "b")
    )

    diff = compare_snapshots(baseline, final)

    assert diff.created == ("utils.py",)
    assert diff.modified == ()
    assert diff.deleted == ()

    print("Baseline:", baseline.entries["main.py"])
    print("Final:", final.entries["main.py"])
    print("Are they equal?", baseline.entries["main.py"] == final.entries["main.py"])

def test_detects_deleted_files():
    baseline = make_snapshot(
        make_file("main.py", "a"),
        make_file("utils.py", "a")
    )

    final = make_snapshot(
        make_file("main.py", "a")
    )

    diff = compare_snapshots(baseline, final)

    assert diff.created == ()
    assert diff.modified == ()
    assert diff.deleted == ("utils.py",)

def test_detects_modified_file():
    baseline = make_snapshot(
        make_file("main.py", "a")
    )

    final = make_snapshot(
        make_file("main.py", "b")
    )

    diff = compare_snapshots(baseline, final)

    assert diff.created == ()
    assert diff.modified == ("main.py",)
    assert diff.deleted == ()

def test_unchanged_files_are_not_reported():
    baseline = make_snapshot(
        make_file("main.py", "a")
    )

    final = make_snapshot(
        make_file("main.py", "a")
    )

    diff = compare_snapshots(baseline, final)

    assert diff.created == ()
    assert diff.modified == ()
    assert diff.deleted == ()


def test_detects_fingerprint_type_change():
    baseline = make_snapshot(
        make_file("main.py", "a")
    )

    final = make_snapshot(
        FileSnapshot(
            relative_path="main.py",
            entry_type=FileEntryType.FILE,
            fingerprint="a" * 64,
            fingerprint_type=FingerprintType.HMAC_SHA256
        )
    )

    diff = compare_snapshots(baseline, final)

    assert diff.modified == ("main.py",)


def test_detects_file_to_symlink_transition():
    baseline = make_snapshot(
        make_file("main.py", "a")
    )

    final = make_snapshot(
        make_symlink("main.py", "other.py")
    )

    diff = compare_snapshots(baseline, final)

    assert diff.modified == ("main.py",)


def test_detects_symlink_target_change():
    baseline = make_snapshot(
        make_symlink("config", "config-v1")
    )

    final = make_snapshot(
        make_symlink("config", "config-v2")
    )

    diff = compare_snapshots(baseline, final)

    assert diff.modified == ("config",)


def test_detects_symlink_to_file_transition():
    baseline = make_snapshot(
        make_symlink("config", "config-v1")
    )

    final = make_snapshot(
        make_file("config", "a")
    )

    diff = compare_snapshots(baseline, final)

    assert diff.modified == ("config",)


def test_rejects_incomplete_baseline():
    baseline = WorkspaceSnapshot(
        entries={},
        complete=False,
        errors=("PermissionError",)
    )

    final = make_snapshot(
        make_file("main.py", "a")
    )

    with pytest.raises(IncompleteSnapshotError):
        compare_snapshots(baseline, final)


def test_rejects_incomplete_final_snapshot():
    baseline = make_snapshot(
        make_file("main.py", "a")
    )

    final = WorkspaceSnapshot(
        entries={},
        complete=False,
        errors=("PermissionError",)
    )

    with pytest.raises(IncompleteSnapshotError):
        compare_snapshots(baseline, final)


@pytest.mark.parametrize("baseline, final", [
    (None, make_snapshot()),
    (make_snapshot(), None),
    ({}, make_snapshot()),
    (make_snapshot(), {}),
])
def test_rejects_invalid_snapshot_arguments(baseline, final):
    with pytest.raises(TypeError):
        compare_snapshots(baseline, final)


def test_diff_paths_are_sorted_deterministically():
    baseline = make_snapshot()

    final = make_snapshot(
        make_file("z.py", "a"),
        make_file("a.py", "b"),
        make_file("m.py", "c")
    )

    diff = compare_snapshots(baseline, final)

    assert diff.created == ("a.py", "m.py", "z.py")



