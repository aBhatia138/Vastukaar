import pytest 

from src.verification.project import (
    ProjectDetector,
    ProjectInfo,
    DependencyStatus
)

def test_detect_python_project(tmp_path):
    (tmp_path / "pyproject.toml").write_text(
        "[project]\nname = 'sample'\nversion = '1.0.0'\n",
        encoding="utf-8",
    )

    (tmp_path / "pytest.ini").write_text(
        "[pytest]\n",
        encoding="utf-8",
    )

    detector = ProjectDetector(tmp_path)
    result = detector.detect()

    assert isinstance(result, ProjectInfo)
    assert result.is_python_project is True 
    assert "pyproject.toml" in result.project_files 
    assert "pytest.ini" in result.test_config_files 

def test_detect_non_python_project(tmp_path):
    (tmp_path / "README.md").write_text(
        "# Sample",
        encoding="utf-8",
    )

    result = ProjectDetector(tmp_path).detect()

    assert result.is_python_project is False 

def test_inspect_planned_requirements(tmp_path):
    (tmp_path / "requirements.txt").write_text(
        "pytest==9.2.0\nrequests==2.32.0\n",
        encoding="utf-8",
    )

    detector = ProjectDetector(tmp_path)
    print(detector.detect())

    result = ProjectDetector(tmp_path).inspect_dependencies()

    assert result.status == DependencyStatus.SUPPORTED
    assert result.dependencies == (
        "pytest==9.2.0",
        "requests==2.32.0",
    )

    assert result.errors == ()

@pytest.mark.parametrize(
    "dependency",
    [
        "requests",
        "requests>=2.0",
        "git+https://example.com/repo.git",
        "-e ./local-package",
        "./local-package",
        "requests @ https://example.com/requests.whl",
    ],
)
def test_reject_unsupported_requirements(tmp_path, dependency):
    (tmp_path / "requirements.txt").write_text(
        dependency + "\n",
        encoding="utf-8",
    )

    result = ProjectDetector(tmp_path).inspect_dependencies()

    assert result.status == DependencyStatus.UNSUPPORTED
    assert result.errors


def test_reject_multiple_dependency_files(tmp_path):
    (tmp_path / "requirements.txt").write_text(
        "pytest==9.2.0\n",
        encoding="utf-8",
    )
    (tmp_path / "pyproject.toml").write_text(
        "[project]\n"
        "name = 'sample'\n"
        "version = '1.0.0'\n"
        "dependencies = ['pytest==9.2.0']\n",
        encoding="utf-8",
    )

    result = ProjectDetector(tmp_path).inspect_dependencies()

    assert result.status == DependencyStatus.UNSUPPORTED


def test_inspect_pinned_pyproject_dependencies(tmp_path):
    (tmp_path / "pyproject.toml").write_text(
        "[project]\n"
        "name = 'sample'\n"
        "version = '1.0.0'\n"
        "dependencies = ['pytest==9.2.0']\n",
        encoding="utf-8",
    )

    result = ProjectDetector(tmp_path).inspect_dependencies()

    assert result.status == DependencyStatus.SUPPORTED
    assert result.dependencies == ("pytest==9.2.0",)


def test_no_dependency_declaration(tmp_path):
    (tmp_path / "pytest.ini").write_text(
        "[pytest]\n",
        encoding="utf-8",
    )

    result = ProjectDetector(tmp_path).inspect_dependencies()

    assert result.status == DependencyStatus.NOT_DECLARED
