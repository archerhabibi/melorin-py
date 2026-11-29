"""PRE-010: one canonical API version across pyproject, app and OpenAPI."""

import json
import re
from pathlib import Path

from melorin._version import __version__
from melorin.app import app

ROOT = Path(__file__).resolve().parents[4]
API = Path(__file__).resolve().parents[2]


def _pyproject_version() -> str:
    m = re.search(r'(?ms)^\[project\].*?^version\s*=\s*"([^"]+)"', (API / "pyproject.toml").read_text())
    assert m
    return m.group(1)


def test_app_version_matches_pyproject():
    assert app.version == __version__ == _pyproject_version()


def test_committed_openapi_matches_app_version():
    spec = json.loads((ROOT / "packages" / "api-client" / "openapi.json").read_text())
    assert spec["info"]["version"] == app.version
