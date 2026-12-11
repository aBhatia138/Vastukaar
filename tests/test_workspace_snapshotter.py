
import hashlib
from pathlib import Path 
import pytest


from src.verification.models import FileEntryType, FingerprintType
import src.verification.snapshotter as snapshotter
from src.verification.snapshotter import WorkspaceSnapshotter



def make_snapshotter(tmp_path):
    return WorkspaceSnapshotter(tmp_path)


def test_snapshot_hashes_regular_file(tmp_path):
    content = b"print('Hello, world!')"
    (tmp_path / "main.py").write_bytes(content)

    snapshot = make_snapshotter(tmp_path).create_snapshot()

    entry = snapshot.entries["main.py"]

    assert snapshot.complete is True
    assert entry.entry_type == FileEntryType.FILE
    assert entry.fingerprint == hashlib.sha256(content).hexdigest()
    assert entry.fingerprint_type == FingerprintType.SHA256


def test_snapshot_handles_nested_directories(tmp_path):
    source_dir = tmp_path / "src" / "agent"
    source_dir.mkdir(parents=True)
    (source_dir / "main.py").write_text("print('hello')")

    snapshot = make_snapshotter(tmp_path).create_snapshot()

    assert "src/agent/main.py" in snapshot.entries
    assert snapshot.complete is True


@pytest.mark.parametrize(
    "directory_name",
    [
        ".git",
        ".venv",
        "venv",
        "__pycache__",
        ".pytest_cache",
        "node_modules",
    ],
)
def test_snapshot_excludes_generated_directories(
    tmp_path,
    directory_name,
):
    excluded = tmp_path / directory_name
    excluded.mkdir()

    (excluded / "generated.py").write_text("print('ignored')")

    snapshot = make_snapshotter(tmp_path).create_snapshot()

    assert not any(
        path.startswith(directory_name + "/")
        for path in snapshot.entries
    )
    assert snapshot.complete is True


def test_snapshot_excludes_matching_directory_names_at_any_depth(tmp_path):
    project_dir = tmp_path / "src" / "venv"
    project_dir.mkdir(parents=True)

    (project_dir / "important.py").write_text("print('ignored')")

    snapshot = make_snapshotter(tmp_path).create_snapshot()

    assert "src/venv/important.py" not in snapshot.entries
    assert snapshot.complete is True


def test_snapshot_records_file_symlink(tmp_path):
    target = tmp_path / "target.txt"
    target.write_text("target content")

    link = tmp_path / "link.txt"

    try:
        link.symlink_to(target)
    except (OSError, NotImplementedError):
        pytest.skip("Symlink creation is not supported.")

    snapshot = make_snapshotter(tmp_path).create_snapshot()

    entry = snapshot.entries["link.txt"]

    assert entry.entry_type == FileEntryType.SYMLINK
    assert entry.link_target == str(target)
    assert entry.fingerprint is None


def test_snapshot_does_not_follow_directory_symlink(tmp_path):
    outside = tmp_path.parent / f"{tmp_path.name}_outside"
    outside.mkdir(exist_ok=True)

    outside_file = outside / "external.py"
    outside_file.write_text("print('outside')")

    link = tmp_path / "external"

    try:
        link.symlink_to(outside, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("Directory symlink creation is not supported.")

    try:
        snapshot = make_snapshotter(tmp_path).create_snapshot()

        assert "external" in snapshot.entries
        assert snapshot.entries["external"].entry_type == FileEntryType.SYMLINK
        assert "external/external.py" not in snapshot.entries
        assert snapshot.complete is True
    finally:
        outside_file.unlink(missing_ok=True)
        outside.rmdir()


@pytest.mark.parametrize(
    "filename",
    [
        ".env",
        ".env.production",
        ".envrc",
        ".env.local",
        ".env.production",
        "id_rsa",
        "credentials",
        ".netrc",
        "private.key",
        "certificate.p12",
        "certificate.pfx",
    ],
)
def test_sensitive_files_are_not_hashed_yet(tmp_path, filename):
    (tmp_path / filename).write_text("sensitive content")

    snapshot = make_snapshotter(tmp_path).create_snapshot()

    assert snapshot.complete is False
    assert filename not in snapshot.entries
    assert any(
        "Sensitive-file fingerprinting" in error
        for error in snapshot.errors
    )


def test_env_example_is_not_treated_as_sensitive(tmp_path):
    (tmp_path / ".env.example").write_text("API_KEY=example")

    snapshot = make_snapshotter(tmp_path).create_snapshot()

    assert snapshot.complete is True
    assert ".env.example" in snapshot.entries


def test_rejects_nonexistent_workspace(tmp_path):
    with pytest.raises(FileNotFoundError):
        WorkspaceSnapshotter(tmp_path / "missing")


def test_rejects_file_as_workspace_root(tmp_path):
    file_path = tmp_path / "main.py"
    file_path.write_text("print('hello')")

    with pytest.raises(NotADirectoryError):
        WorkspaceSnapshotter(file_path)

def test_snapshot_is_incomplete_when_directory_scan_fails(
        tmp_path,
        monkeypatch,
):
    workspace = tmp_path / "workspace"
    workspace.mkdir()

    restricted_dir = workspace / "restricted"
    restricted_dir.mkdir()

    main_file = workspace / "main.py"
    main_file.write_text("print('hello')")

    original_walk = snapshotter.os.walk 

    def walk_with_error(top, *args, **kwargs):
        onerror = kwargs["onerror"]

        simulated_error = PermissionError(
            13,
            "Permission denied",
            str(restricted_dir),
        )
        onerror(simulated_error)

        yield from original_walk(top, *args, **kwargs)

    monkeypatch.setattr(
        snapshotter.os,
        "walk",
        walk_with_error,
    )

    result = snapshotter.WorkspaceSnapshotter(
        workspace
    ).create_snapshot()

    assert result.complete is False 

    assert any(
        "restricted" in error and "PermissionError" in error
        for error in result.errors
    )

    assert "main.py" in result.entries 

def test_snapshot_is_incomplete_when_file_inspection_fails(
    tmp_path,
    monkeypatch,
):
    workspace = tmp_path / "workspace"
    workspace.mkdir()

    problematic_file = workspace / "problematic.py"
    problematic_file.write_text("print('problematic')")

    healthy_file = workspace / "healthy.py"
    healthy_file.write_text("print('healthy')")

    original_lstat = Path.lstat

    def failing_lstat(path):
        if path == problematic_file:
            raise PermissionError(
                13,
                "Permission denied",
                str(path),
            )

        return original_lstat(path)

    monkeypatch.setattr(Path, "lstat", failing_lstat)

    result = WorkspaceSnapshotter(workspace).create_snapshot()

    assert result.complete is False

    assert "problematic.py" not in result.entries
    assert "healthy.py" in result.entries

    assert any(
        "problematic.py" in error and "PermissionError" in error
        for error in result.errors
    )
