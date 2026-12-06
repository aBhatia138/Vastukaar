import os
import heapq 
import tempfile
from pathlib import Path

MAX_INVENTORY_ERRORS = 100

EXCLUDED_DIRECTORIES = frozenset({
    ".git",
    ".venv",
    "__pycache__",
    ".pytest_cache",
    "node_modules",
})

SENSITIVE_FILENAMES = frozenset({
    "id_rsa",
    "id_dsa",
    "id_ecdsa",
    "id_ed25519",
    "credentials",
    ".netrc",
})

SENSITIVE_SUFFIXES = frozenset({
    ".key",
    ".p12",
    ".pfx",
})


class RepositoryTools:

    def __init__(self, workspace_root: str):
        self.workspace_root = Path(workspace_root).resolve()

        if not self.workspace_root.exists():
            raise FileNotFoundError(
                f"Workspace does not exist: {self.workspace_root}"
            )

        if not self.workspace_root.is_dir():
            raise NotADirectoryError(
                f"Workspace is not a directory: {self.workspace_root}"
            )

    def _resolve_path(self, relative_path: str) -> Path:
        """Resolve a path and ensure it remains inside the workspace."""

        target_path = (
            self.workspace_root / relative_path
        ).resolve(strict=False)

        try:
            target_path.relative_to(self.workspace_root)

        except ValueError:
            raise PermissionError(
                "Access outside the workspace is not permitted."
            )

        if not target_path.exists():
            raise FileNotFoundError(
                f"Path does not exist: {relative_path}"
            )

        return target_path

    def _is_excluded_directory_path(self, path: Path) -> bool:
        """Check whether a path is inside an excluded directory."""

        relative_path = path.relative_to(self.workspace_root)

        return any(
            part.casefold() in EXCLUDED_DIRECTORIES
            for part in relative_path.parts
        )

    def _is_sensitive_file(self, path: Path) -> bool:
        """Identify files that may contain credentials or private keys."""

        filename = path.name.casefold()
        suffix = path.suffix.casefold()

        # Allow the example file because it should contain placeholders.
        if filename == ".env.example":
            return False

        # Block .env and environment-specific variants.
        if filename == ".env" or filename.startswith(".env."):
            return True

        if filename in SENSITIVE_FILENAMES:
            return True

        if suffix in SENSITIVE_SUFFIXES:
            return True

        return False

    def _ensure_path_is_accessible(self, path: Path) -> None:
        """Enforce directory and sensitive-file access restrictions."""

        if self._is_excluded_directory_path(path):
            raise PermissionError(
                "Access to generated or internal directories is not permitted."
            )

        if self._is_sensitive_file(path):
            raise PermissionError(
                "Access to sensitive files is not permitted."
            )

    def _is_excluded_directory_name(self, name: str) -> bool:
        #Check whether a directory name is excluded

        return name.casefold() in EXCLUDED_DIRECTORIES

    def list_directory(self, relative_path: str = ".") -> list[dict]:
        """List the immediate contents of an accessible directory."""

        directory = self._resolve_path(relative_path)
        self._ensure_path_is_accessible(directory)

        if not directory.is_dir():
            raise NotADirectoryError(
                f"Not a directory: {relative_path}"
            )

        entries = []

        for entry in sorted(directory.iterdir()):

            # Do not expose generated directories.
            if entry.is_dir() and entry.name.casefold() in EXCLUDED_DIRECTORIES:
                continue

            # Do not expose sensitive files.
            if entry.is_file() and self._is_sensitive_file(entry):
                continue

            entries.append({
                "name": entry.name,
                "type": "directory" if entry.is_dir() else "file"
            })

        return entries

    def read_file(self, relative_path: str) -> str:
        """Read an accessible UTF-8 text file inside the workspace."""

        file_path = self._resolve_path(relative_path)
        self._ensure_path_is_accessible(file_path)

        if not file_path.is_file():
            raise IsADirectoryError(
                f"Not a file: {file_path}"
            )

        max_file_size = 1_000_000

        if file_path.stat().st_size > max_file_size:
            raise ValueError(
                "File is too large to read (maximum 1 MB)."
            )

        return file_path.read_text(encoding="utf-8")

    def search_files(
        self,
        query: str,
        relative_path: str = ".",
        max_results: int = 100
    ) -> list[dict]:
        """Search accessible repository text files for a query."""

        if not isinstance(query, str) or not query.strip():
            raise ValueError(
                "Search query cannot be empty."
            )

        if not isinstance(max_results, int) or isinstance(max_results, bool):
            raise TypeError(
                "max_results must be an integer."
            )

        if max_results < 1:
            raise ValueError(
                "max_results must be at least 1."
            )

        # Enforce an upper bound to prevent excessively large results.
        max_results = min(max_results, 500)

        search_directory = self._resolve_path(relative_path)
        self._ensure_path_is_accessible(search_directory)

        if not search_directory.is_dir():
            raise NotADirectoryError(
                f"Not a directory: {relative_path}"
            )

        query = query.casefold()
        matches = []
        max_file_size = 1_000_000

        for current_root, directories, filenames in os.walk(
            search_directory,
            followlinks=False
        ):
            # Prevent traversal into generated directories.
            directories[:] = sorted(
                directory
                for directory in directories
                if directory.casefold() not in EXCLUDED_DIRECTORIES
            )

            for filename in sorted(filenames):

                candidate = Path(current_root) / filename

                try:
                    file_path = self._resolve_path(
                        candidate.relative_to(
                            self.workspace_root
                        ).as_posix()
                    )

                    self._ensure_path_is_accessible(file_path)

                except (PermissionError, FileNotFoundError):
                    continue

                if not file_path.is_file():
                    continue

                try:
                    if file_path.stat().st_size > max_file_size:
                        continue

                    file_bytes = file_path.read_bytes()

                    # Skip likely binary files.
                    if b"\x00" in file_bytes:
                        continue

                    content = file_bytes.decode("utf-8")

                except (OSError, UnicodeDecodeError):
                    continue

                for line_number, line in enumerate(
                    content.splitlines(),
                    start=1
                ):
                    if query in line.casefold():

                        matches.append({
                            "file": file_path.relative_to(
                                self.workspace_root
                            ).as_posix(),
                            "line_number": line_number,
                            "line": line.strip()
                        })

                        if len(matches) >= max_results:
                            return matches

        return matches

    def _resolve_write_path(self, relative_path: str) -> Path:
        """Resolve a write target while enforcing workspace boundaries."""

        if not isinstance(relative_path, str) or not relative_path.strip():
            raise ValueError(
                "relative_path must be a non-empty string."
            )

        requested_path = Path(relative_path)

        if requested_path.is_absolute() or requested_path.drive:
            raise PermissionError(
                "Absolute paths are not permitted."
            )

        if ".." in requested_path.parts:
            raise PermissionError(
                "Parent-directory traversal is not permitted."
            )

        candidate_path = self.workspace_root / requested_path

        # Reject symlinks in every existing path component.
        current_path = self.workspace_root

        for part in requested_path.parts:
            current_path = current_path / part

            if current_path.is_symlink():
                raise PermissionError(
                    "Writing through symbolic links is not permitted."
                )

        target_path = candidate_path.resolve(strict=False)

        try:
            target_path.relative_to(self.workspace_root)

        except ValueError:
            raise PermissionError(
                "Access outside the workspace is not permitted."
            )

        if target_path == self.workspace_root:
            raise IsADirectoryError(
                "The workspace root is a directory, not a file."
            )

        self._ensure_path_is_accessible(target_path)

        if target_path.exists() and not target_path.is_file():
            raise IsADirectoryError(
                f"Not a file: {relative_path}"
            )

        return target_path

    def write_file(self, relative_path: str, content: str) -> dict:
        #Create or atomically replace a UTF-8 text file

        if not isinstance(content, str):
            raise TypeError(
                "content must be a string. "
            )

        file_path = self._resolve_write_path(relative_path)
        parent_directory = file_path.parent

        if not parent_directory.is_dir():
            raise FileNotFoundError(
                f"Parent directory does not exist: {relative_path}"
            )

        content_bytes = content.encode("utf-8")

        #Determine whether this operation creates, modifies, 
        #or leaves the destination unchanged

        if file_path.exists():
            existing_bytes = file_path.read_bytes()

            if existing_bytes == content_bytes:
                return {
                    "path": file_path.relative_to(
                        self.workspace_root
                    ).as_posix(),
                    "bytes_written": 0,
                    "change_type": "unchanged",
                    "content_changed": False,
                    "success": True 
                }

            change_type = "modified" 

        else:
            change_type = "created"

        temporary_path = None 

        try:
            file_descriptor, temporary_name = tempfile.mkstemp(
                prefix=f".{file_path.name}.",
                suffix=".tmp",
                dir=parent_directory,
            )

            temporary_path = Path(temporary_name)

            with os.fdopen(file_descriptor, "wb") as temporary_file:
                temporary_file.write(content_bytes)
                temporary_file.flush()
                os.fsync(temporary_file.fileno())

            os.replace(temporary_path, file_path)

        finally:
            if temporary_path is not None and temporary_path.exists():
                temporary_path.unlink()

        return {
            "path": file_path.relative_to(
                self.workspace_root
            ).as_posix(),
            "bytes_written": len(content_bytes),
            "change_type": change_type,
            "content_changed": True,
            "success": True 
        }

    
    def inventory_workspace(self, max_entries: int = 200) -> dict:
        """
        Recursively inventory the workspace without following symlinks.

        Counts are calculated across the entire accessible workspace.
        The returned path lists are bounded by max_entries.

        The workspace root is included in directory_count but is not
        included in the directories list or max_entries limit.

        Error details are bounded by MAX_INVENTORY_ERRORS, while
        error_count tracks every error encountered.
        """

        if isinstance(max_entries, bool) or not isinstance(max_entries, int):
            raise TypeError("max_entries must be an integer.")

        if not 1 <= max_entries <= 1000:
            raise ValueError("max_entries must be between 1 and 1000.")

        file_count = 0
        subdirectory_count = 0
        symlink_count = 0

        errors = []
        error_count = 0

        def record_error(
            error: OSError,
            fallback_path=None
        ) -> None:
            nonlocal error_count

            error_count += 1

            # Retain only the first MAX_INVENTORY_ERRORS details.
            if len(errors) >= MAX_INVENTORY_ERRORS:
                return

            error_path = error.filename or fallback_path

            if error_path is None:
                relative_path = "<workspace>"
            else:
                try:
                    error_path = Path(error_path)

                    if not error_path.is_absolute():
                        error_path = self.workspace_root / error_path

                    relative_path = (
                        error_path
                        .relative_to(self.workspace_root)
                        .as_posix()
                    )

                except (ValueError, OSError):
                    # Never expose paths outside the workspace.
                    relative_path = "<outside-workspace>"

            # strerror normally contains the OS error description
            # without embedding the absolute filesystem path.
            message = error.strerror or "Filesystem operation failed."

            errors.append({
                "path": relative_path,
                "error": type(error).__name__,
                "message": message
            })

        def handle_walk_error(error: OSError) -> None:
            record_error(error)

        def discover_entries():
            nonlocal file_count
            nonlocal subdirectory_count
            nonlocal symlink_count

            for current_root, dirnames, filenames in os.walk(
                self.workspace_root,
                topdown=True,
                followlinks=False,
                onerror=handle_walk_error
            ):
                current_path = Path(current_root)

                dirnames.sort()
                filenames.sort()

                accessible_directories = []

                for dirname in dirnames:
                    directory_path = current_path / dirname

                    relative_path = (
                        directory_path
                        .relative_to(self.workspace_root)
                        .as_posix()
                    )

                    if directory_path.is_symlink():
                        symlink_count += 1
                        yield (relative_path, "symlink")
                        continue

                    if self._is_excluded_directory_name(dirname):
                        continue

                    accessible_directories.append(dirname)
                    subdirectory_count += 1

                    yield (relative_path, "directory")

                # Prevent traversal into excluded directories and symlinks.
                dirnames[:] = accessible_directories

                for filename in filenames:
                    file_path = current_path / filename

                    relative_path = (
                        file_path
                        .relative_to(self.workspace_root)
                        .as_posix()
                    )

                    if file_path.is_symlink():
                        symlink_count += 1
                        yield (relative_path, "symlink")
                        continue

                    if self._is_sensitive_file(file_path):
                        continue

                    try:
                        if not file_path.is_file():
                            continue

                    except OSError as error:
                        record_error(
                            error,
                            fallback_path=file_path
                        )
                        continue

                    file_count += 1
                    yield (relative_path, "file")

        # Retain only the lexicographically earliest max_entries paths.
        # This keeps the retained path collection bounded while scanning
        # the entire workspace.
        selected_entries = heapq.nsmallest(
            max_entries,
            discover_entries()
        )

        files = []
        directories = []
        symlinks = []

        for relative_path, entry_type in selected_entries:
            if entry_type == "file":
                files.append(relative_path)

            elif entry_type == "directory":
                directories.append(relative_path)

            elif entry_type == "symlink":
                symlinks.append(relative_path)

        directory_count = subdirectory_count + 1

        total_entries = file_count + directory_count

        returned_entry_count = len(selected_entries)

        discoverable_entry_count = (
            file_count
            + subdirectory_count
            + symlink_count
        )

        omitted_entry_count = (
            discoverable_entry_count - returned_entry_count
        )

        return {
            "files": files,
            "directories": directories,
            "symlinks": symlinks,

            "file_count": file_count,
            "subdirectory_count": subdirectory_count,
            "directory_count": directory_count,
            "symlink_count": symlink_count,
            "total_entries": total_entries,

            "returned_entry_count": returned_entry_count,
            "omitted_entry_count": omitted_entry_count,

            "complete": error_count == 0,
            "truncated": omitted_entry_count > 0,

            "error_count": error_count,
            "errors_truncated": error_count > len(errors),
            "errors": errors
        }
