import hashlib 
import pytest 
from src.verification import snapshotter
from src.verification.snapshotter import WorkspaceSnapshotter

def test_hash_succeeds_on_first_attempt(tmp_path, monkeypatch):
    file_path = tmp_path / "main.py"
    file_path.write_text("print('hello')")

    expected = hashlib.sha256(
        b"print('hello')"
    ).hexdigest()

    calls = []

    def fake_hash(path, initial_stat):
        calls.append(initial_stat)
        return expected 

    monkeypatch.setattr(
        WorkspaceSnapshotter,
        "_hash_regular_file",
        fake_hash,
    )

    result = WorkspaceSnapshotter._hash_regular_file_with_retries(
        file_path
    )

    assert result == expected 
    assert len(calls) == 1 

def test_hash_retries_after_failure(tmp_path, monkeypatch):
    file_path = tmp_path / "main.py"
    file_path.write_text("print('hello')")

    expected = hashlib.sha256(
        b"print('hello')"
    ).hexdigest()

    calls = []

    def fake_hash(path, initial_stat):
        calls.append(initial_stat)

        if len(calls) == 1:
            raise RuntimeError("Simulated file instability")

        return expected

    monkeypatch.setattr(
        WorkspaceSnapshotter,
        "_hash_regular_file",
        fake_hash,
    )

    result = WorkspaceSnapshotter._hash_regular_file_with_retries(
        file_path
    )

    assert result == expected
    assert len(calls) == 2


def test_hash_fails_after_maximum_retries(tmp_path, monkeypatch):
    file_path = tmp_path / "main.py"
    file_path.write_text("print('hello')")

    calls = []

    def fake_hash(path, initial_stat):
        calls.append(initial_stat)
        raise RuntimeError("Simulated file instability")

    monkeypatch.setattr(
        WorkspaceSnapshotter,
        "_hash_regular_file",
        fake_hash,
    )

    with pytest.raises(RuntimeError, match="stable file snapshot"):
        WorkspaceSnapshotter._hash_regular_file_with_retries(
            file_path
        )

    assert len(calls) == 3

from pathlib import Path


def test_each_retry_obtains_fresh_metadata(tmp_path, monkeypatch):
    file_path = tmp_path / "main.py"
    file_path.write_text("print('hello')")

    original_lstat = Path.lstat
    metadata_calls = []
    hash_calls = []

    def tracked_lstat(path):
        result = original_lstat(path)

        if path == file_path:
            metadata_calls.append(result)

        return result

    monkeypatch.setattr(Path, "lstat", tracked_lstat)

    def fake_hash(path, initial_stat):
        hash_calls.append(initial_stat)

        if len(hash_calls) == 1:
            raise RuntimeError("Simulated file instability")

        return "a" * 64

    monkeypatch.setattr(
        WorkspaceSnapshotter,
        "_hash_regular_file",
        fake_hash,
    )

    result = WorkspaceSnapshotter._hash_regular_file_with_retries(
        file_path
    )

    assert result == "a" * 64
    assert len(metadata_calls) == 2
    assert len(hash_calls) == 2
    assert hash_calls[0] == metadata_calls[0]
    assert hash_calls[1] == metadata_calls[1]

