"""Application version consistency tests."""

import tomllib
from pathlib import Path

from app import APPLICATION_NAME, GENERATOR, __version__
from app.main import app


def test_runtime_version_matches_project_metadata():
    with (Path(__file__).resolve().parents[1] / "pyproject.toml").open("rb") as project_file:
        project = tomllib.load(project_file)

    assert __version__ == project["project"]["version"]


def test_fastapi_exposes_application_metadata():
    assert app.title == APPLICATION_NAME
    assert app.version == __version__
    assert GENERATOR == f"{APPLICATION_NAME} {__version__}"
