#!/usr/bin/env python3
"""Release guard (PRE-010/PRE-011): a release tag must equal the canonical API version.

    python scripts/check_release_version.py v0.1.0     # exit 0 only if apps/api/pyproject.toml says 0.1.0
    python scripts/check_release_version.py            # prints the canonical version

The canonical version lives in ``[project].version`` of ``apps/api/pyproject.toml``; ``melorin._version``,
the OpenAPI snapshot and the release workflow all derive from it.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

PYPROJECT = Path(__file__).resolve().parents[1] / "apps" / "api" / "pyproject.toml"
TAG_RE = re.compile(r"^v(\d+\.\d+\.\d+)$")


def canonical_version(text: str | None = None) -> str:
    text = PYPROJECT.read_text(encoding="utf-8") if text is None else text
    m = re.search(r'(?ms)^\[project\].*?^version\s*=\s*"([^"]+)"', text)
    if not m:
        raise SystemExit("cannot find [project].version in apps/api/pyproject.toml")
    return m.group(1)


def check_tag(tag: str, version: str) -> str | None:
    """Return an error message, or None when ``tag`` is a plain vX.Y.Z equal to ``version``."""
    m = TAG_RE.match(tag)
    if not m:
        return f"tag {tag!r} is not a plain vX.Y.Z release tag"
    if m.group(1) != version:
        return f"tag {tag} does not match apps/api/pyproject.toml version {version}; bump the version first"
    return None


def main(argv: list[str]) -> int:
    version = canonical_version()
    if not argv:
        print(version)
        return 0
    err = check_tag(argv[0], version)
    if err:
        print(f"release guard failed: {err}", file=sys.stderr)
        return 1
    print(f"release guard ok: {argv[0]} == {version}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
