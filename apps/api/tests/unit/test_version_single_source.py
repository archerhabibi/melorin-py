"""PRE-010: one release version. ``melorin.__version__`` is canonical; the guard rejects every divergence."""

from __future__ import annotations

import importlib.util
import json
import shutil
from pathlib import Path

import pytest

import melorin
from melorin.app import app

ROOT = Path(__file__).resolve().parents[4]


def _guard():
    spec = importlib.util.spec_from_file_location("check_version", ROOT / "scripts" / "check_version.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_api_reports_the_package_version():
    assert app.version == melorin.__version__


def test_every_declared_version_is_the_canonical_one():
    guard = _guard()
    found = guard.collect(ROOT)
    assert guard.problems(found) == []
    assert set(found.values()) == {melorin.__version__}


def test_the_repository_guard_passes_on_this_tree():
    assert _guard().main([]) == 0


def test_a_diverging_source_is_reported():
    guard = _guard()
    found = guard.collect(ROOT)
    found["apps/api/pyproject.toml"] = "0.1.0"
    assert any("apps/api/pyproject.toml" in line and "0.1.0" in line for line in guard.problems(found))


@pytest.mark.parametrize("version", ["1", "1.0", "v1.0.0", "1.0.0.0", "01.0.0", "1.0.0 "])
def test_a_non_semver_canonical_version_is_reported(version):
    guard = _guard()
    assert any("SemVer" in line for line in guard.problems({"apps/api/melorin/__init__.py (__version__)": version}))


def test_prerelease_versions_are_semver():
    assert _guard().problems({"a": "1.0.0-rc.1", "b": "1.0.0-rc.1"}) == []


def test_the_release_tag_must_be_v_plus_the_version():
    guard = _guard()
    found = guard.collect(ROOT)
    assert guard.problems(found, f"v{melorin.__version__}") == []
    assert any("release tag" in line for line in guard.problems(found, "v9.9.9"))
    assert any("release tag" in line for line in guard.problems(found, melorin.__version__))  # a tag without the `v`


def test_a_tampered_package_json_fails_the_guard(tmp_path, monkeypatch):
    guard = _guard()
    for rel in ("apps/api/melorin/__init__.py", "apps/api/pyproject.toml", "packages/api-client/openapi.json", *guard.PACKAGE_JSONS):
        dest = tmp_path / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / rel, dest)
    assert guard.problems(guard.collect(tmp_path)) == []
    path = tmp_path / "apps/store-web/package.json"
    data = json.loads(path.read_text())
    data["version"] = "2.0.0"
    path.write_text(json.dumps(data))
    assert any("apps/store-web/package.json" in line for line in guard.problems(guard.collect(tmp_path)))


def test_a_missing_version_line_is_an_error_not_a_pass(tmp_path):
    guard = _guard()
    (tmp_path / "apps/api/melorin").mkdir(parents=True)
    (tmp_path / "apps/api/melorin/__init__.py").write_text("import sys\n")
    with pytest.raises(ValueError):
        guard.canonical_version(tmp_path)
