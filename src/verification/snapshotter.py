import hashlib 
import os 
import stat 

from pathlib import Path 

from src.verification.models import (
    FileEntryType,
    FileSnapshot,
    FingerprintType,
    WorkspaceSnapshot
)

SNAPSHOT_EXCLUDED_DIRECTORIES = {
    ".git",
    ".venv",
    "venv",
    "__pycache__",
    ".pytest_cache",
    "node_modules"
}

MAX_HASH_CHUNK_SIZE = 1024 * 1024 #1MB

MAX_HASH_RETRIES = 2

class WorkspaceSnapshotter:
    def __init__(self, workspace_root: str | Path):
        self.workspace_root = Path(workspace_root).resolve(strict=True)

        if not self.workspace_root.is_dir():
            raise NotADirectoryError(
                "workspace_root must be an existing directory. "
            )

    def create_snapshot(self) -> WorkspaceSnapshot:
        entries: dict[str, FileSnapshot] = {}
        errors: list[str] = []

        def record_error(path: Path | None, error: Exception) -> None:
            if path is None:
                relative_path = "<workspace>"

            else:
                try:
                    relative_path = path.relative_to(
                        self.workspace_root
                    ).as_posix()

                except ValueError:
                    relative_path = "<workspace>"

            errors.append(
                f"Unable to inspect '{relative_path}': "
                f"{type(error).__name__}"
            )

        def record_symlink(path: Path, relative_path: str) -> None:
            target = os.readlink(path)

            entries[relative_path] = FileSnapshot(
                relative_path=relative_path,
                entry_type=FileEntryType.SYMLINK,
                link_target=target
            )

        def on_walk_error(error: OSError) -> None:
            filename = getattr(error, "filename", None)
            path = Path(filename) if filename else None 
            record_error(path, error)

        for root, directories, files in os.walk(
            self.workspace_root,
            topdown=True,
            followlinks=False,
            onerror=on_walk_error
        ):
            current_directory = Path(root)

            #Inspect directories and prune excluded directories
            #and directory symlinks before os.walk descends

            for name in directories[:]:
                directory_path = current_directory / name 

                if name in SNAPSHOT_EXCLUDED_DIRECTORIES:
                    directories.remove(name)
                    continue 

                try:
                    directory_stat = directory_path.lstat()

                    if stat.S_ISLNK(directory_stat.st_mode):
                        relative_path = directory_path.relative_to(
                            self.workspace_root
                        ).as_posix()

                        record_symlink(directory_path, relative_path)
                        directories.remove(name)

                    elif not stat.S_ISDIR(directory_stat.st_mode):
                        directories.remove(name)
                        record_error(
                            directory_path,
                            OSError("Unexpected filesystem entry type "),
                        )

                except OSError as e:
                    directories.remove(name)
                    record_error(directory_path, e)

            #Inspect files 
            for name in files:
                file_path = current_directory / name

                relative_path = file_path.relative_to(
                    self.workspace_root
                ).as_posix()

                try:
                    file_stat = file_path.lstat()

                    if stat.S_ISLNK(file_stat.st_mode):
                        record_symlink(file_path, relative_path)
                        continue 

                    if not stat.S_ISREG(file_stat.st_mode):
                        record_error(
                            file_path,
                            OSError("Unsupported filesystem entry type"),
                        )
                        continue 

                    if self._is_sensitive_file(file_path):
                        errors.append(
                            "Sensitive-file fingerprinting is not yet coinfigured. "
                        )
                        continue 

                    fingerprint = self._hash_regular_file_with_retries(
                        file_path,
                    )

                    entries[relative_path] = FileSnapshot(
                        relative_path=relative_path,
                        entry_type=FileEntryType.FILE,
                        fingerprint=fingerprint,
                        fingerprint_type=FingerprintType.SHA256
                    )

                except (OSError, RuntimeError) as e:
                    record_error(file_path, e)

        return WorkspaceSnapshot(
            entries=entries,
            complete=not errors,
            errors=tuple(errors),
        )

    @staticmethod
    def _is_sensitive_file(path: Path) -> bool:
        name = path.name.casefold()

        if name == ".env.example":
            return False

        if (
            name == ".env"
            or name.startswith(".env.")
            or name == ".envrc"
        ):
            return True

        sensitive_names = {
            "id_rsa",
            "id_dsa",
            "id_ecdsa",
            "id_ed25519",
            "credentials",
            ".netrc",
        }

        sensitive_suffixes = {".key", ".p12", ".pfx"}

        return (
            name in sensitive_names
            or path.suffix.casefold() in sensitive_suffixes
        )

    @classmethod
    def _hash_regular_file(
        cls,
        path: Path,
        initial_stat: os.stat_result,
    ) -> str:
        digest = hashlib.sha256()

        flags = os.O_RDONLY
        flags |= getattr(os, "O_BINARY", 0)
        flags |= getattr(os, "O_NOFOLLOW", 0)

        descriptor = os.open(path, flags)

        try:
            with os.fdopen(descriptor, "rb") as file:
                opened_stat = os.fstat(file.fileno())

                if not stat.S_ISREG(opened_stat.st_mode):
                    raise RuntimeError(
                        "Filesystem entry changed type during inspection."
                    )

                initial_signature = cls._metadata_signature(initial_stat)
                opened_signature = cls._metadata_signature(opened_stat)

                if initial_signature != opened_signature:
                    raise RuntimeError(
                        "File changed before hashing began."
                    )

                while chunk := file.read(MAX_HASH_CHUNK_SIZE):
                    digest.update(chunk)

                final_stat = os.fstat(file.fileno())
                final_signature = cls._metadata_signature(final_stat)

                if opened_signature != final_signature:
                    raise RuntimeError(
                        "File changed while being hashed."
                    )

        except Exception:
            # fdopen owns and closes the descriptor once constructed.
            raise

        return digest.hexdigest()

    @staticmethod
    def _metadata_signature(file_stat: os.stat_result) -> tuple:
        return (
            file_stat.st_dev,
            file_stat.st_ino,
            file_stat.st_size,
            file_stat.st_mtime_ns,
        )

    @classmethod 
    def _hash_regular_file_with_retries(
        cls,
        path: Path,
        max_retries: int = MAX_HASH_RETRIES
    ) -> str:
        
        last_error = None 

        for attempt in range(max_retries + 1):
            try:
                initial_stat = path.lstat()

                if not stat.S_ISREG(initial_stat.st_mode):
                    raise RuntimeError(
                        "Filesystem entry changed type during inspection. "
                    )

                return cls._hash_regular_file(
                    path,
                    initial_stat,
                )

            except (OSError, RuntimeError) as e:
                last_error = e 

        raise RuntimeError(
            f"Unable to obtain a stable file snapshot after "
            f"{max_retries + 1} attempts. "
        ) from last_error

