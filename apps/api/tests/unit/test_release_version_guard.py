"""PRE-011: the release tag must equal the canonical version, and the installer text must not push `main`."""

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
_spec = importlib.util.spec_from_file_location("check_release_version", ROOT / "scripts" / "check_release_version.py")
guard = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(guard)


def test_matching_plain_tag_passes():
    assert guard.check_tag("v0.1.0", "0.1.0") is None


def test_mismatched_or_malformed_tags_fail():
    assert "does not match" in guard.check_tag("v0.2.0", "0.1.0")
    for bad in ("0.1.0", "v0.1", "v0.1.0-rc1", "main", "v1.0.0.0"):
        assert "plain vX.Y.Z" in guard.check_tag(bad, "0.1.0")


def test_canonical_version_is_the_one_the_app_uses():
    from melorin._version import __version__

    assert guard.canonical_version() == __version__


def test_release_workflow_runs_the_guard_and_publishes_checksums():
    wf = (ROOT / ".github" / "workflows" / "release.yml").read_text()
    assert "check_release_version.py" in wf and "SHA256SUMS" in wf and "--verify-tag" in wf


def test_readmes_recommend_verified_pinned_install_not_main():
    for name in ("README.md", "README.fa.md"):
        text = (ROOT / name).read_text()
        assert "sha256sum -c" in text, name
        assert "/main/get.sh" not in text, name
