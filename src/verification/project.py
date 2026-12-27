import re 
import tomllib

from dataclasses import dataclass 
from enum import Enum 
from pathlib import Path 

class DependencyStatus(str, Enum):
    NOT_DECLARED = "not_declared"
    SUPPORTED = "supported"
    UNSUPPORTED = "unsupported"

@dataclass(frozen=True)
class ProjectInfo:
    is_python_project: bool 
    project_files: tuple[str, ...]
    dependency_files: tuple[str, ...]
    test_config_files: tuple[str, ...]

@dataclass(frozen=True)
class DependencyInspection:
    status: DependencyStatus
    dependencies: tuple[str, ...] = () 
    errors: tuple[str, ...] = ()

class ProjectDetector:

    PROJECT_FILES = (
        "pyproject.toml",
        "setup.py",
        "setup.cfg",
        "requirements.txt",
    )

    TEST_CONFIG_FILES = (
        "pytest.ini",
        "tox.ini",
    )

    EXCLUDED_DIRECTORIES = {
        ".git",
        ".venv",
        "venv",
        "__pycache__",
        ".pytest_cache",
        "node_modules",
    }

    #Deliberately limited grammar 
    #package-name==exact-version 
    PINNED_DEPENDENCY_PATTERN = re.compile(
        r"^[A-Za-z0-9][A-Za-z0-9._-]*"
        r"(?:\[[A-Za-z0-9._,-]+\])?"
        r"==[A-Za-z0-9][A-Za-z0-9.!+_-]*$"
    )

    def __init__(self, workspace_root: Path) -> None:

        if not isinstance(workspace_root, Path):
            raise TypeError(
                "workspace_root must be a pathlib.Path"
            )

        self.workspace_root = workspace_root.resolve(strict=True)

        if not self.workspace_root.is_dir():
            raise NotADirectoryError(
                "workspace_root must be a directory. "
            )

    def detect(self) -> ProjectInfo:

        project_files = tuple(
            filename 
            for filename in self.PROJECT_FILES
            if (self.workspace_root / filename).is_file() 
        )

        test_config_files = tuple(
            filename 
            for filename in self.TEST_CONFIG_FILES
            if (self.workspace_root / filename).is_file()
        )

        dependency_files = tuple(
            filename 
            for filename in ("requirements.txt", "pyproject.toml")
            if filename in project_files
        )

        is_python_project = bool(
            project_files or test_config_files
        )

        return ProjectInfo(
            is_python_project=is_python_project,
            project_files=project_files,
            dependency_files=dependency_files,
            test_config_files=test_config_files,
        )

    def inspect_dependencies(self) -> DependencyInspection:
        
        info = self.detect()

        if dependency_path.is_symlink():
            return DependencyInspection(
                status=DependencyStatus.UNSUPPORTED,
                errors=("Dependency manifest must not be a symbolic link.",),
            )

        if not info.dependency_files:
            return DependencyInspection(
                status=DependencyStatus.NOT_DECLARED,
            )

        dependencies = []
        errors = []

        #Avoid ambiguous dependency declarations for now.
        if len(info.dependency_files) > 1:
            return DependencyInspection(
                status=DependencyStatus.UNSUPPORTED,
                errors=(
                    "Multiple dependency declaration files are present. "
                    "Automatic dependency resolution is not supported.",
                ),
            )

        dependency_file = info.dependency_files[0]
        dependency_path = self.workspace_root / dependency_file

        try:
            if dependency_file == "requirements.txt":
                dependencies = self._read_requirements(
                    dependency_path
                )

            elif dependency_file == "pyproject.toml":
                dependencies = self._read_pyproject(
                    dependency_path
                )

        except (OSError, ValueError, tomllib.TOMLDecodeError) as e:
            errors.append(
                f"{type(e).__name__}: {e}"
            )

        if errors:
            return DependencyInspection(
                status=DependencyStatus.UNSUPPORTED,
                errors=tuple(errors),
            )

        if not dependencies:
            return DependencyInspection(
                status=DependencyStatus.NOT_DECLARED,
            )

        return DependencyInspection(
            status=DependencyStatus.SUPPORTED,
            dependencies=tuple(dependencies),
        )

    def _read_requirements(self, path: Path) -> list[str]:

        dependencies = []

        with path.open("r", encoding="utf-8") as file:
            for line_number, raw_line in enumerate(file, start=1):

                line = raw_line.split("#", 1)[0].strip()

                if not line:
                    continue

                if not self.PINNED_DEPENDENCY_PATTERN.fullmatch(line):
                    raise ValueError(
                        f"Unsupported dependency declaration "
                        f"at line {line_number}: {line}"
                    )

                dependencies.append(line)

        return dependencies

    def _read_pyproject(self, path: Path) -> list[str]:

        with path.open("rb") as file:
            data = tomllib.load(file)

        project = data.get("project", {})

        if not isinstance(project, dict):
            raise ValueError(
                "The [project] section must be a table."
            )

        if "dependencies" in project:
            dependencies = project["dependencies"]

            if not isinstance(dependencies, list):
                raise ValueError(
                    "project.dependencies must be a list."
                )
        else:
            dependencies = []

        if "dependencies" in project.get("dynamic", []):
            raise ValueError(
                "Dynamic dependencies are not supported."
            )

        optional_dependencies = project.get(
            "optional-dependencies",
            {},
        )

        if not isinstance(optional_dependencies, dict):
            raise ValueError(
                "project.optional-dependencies must be a table."
            )

        for group_dependencies in optional_dependencies.values():

            if not isinstance(group_dependencies, list):
                raise ValueError(
                    "Optional dependency groups must be lists."
                )

            dependencies.extend(group_dependencies)

        for dependency in dependencies:

            if (
                not isinstance(dependency, str)
                or not self.PINNED_DEPENDENCY_PATTERN.fullmatch(
                    dependency
                )
            ):
                raise ValueError(
                    f"Unsupported dependency declaration: {dependency}"
                )

        return dependencies



