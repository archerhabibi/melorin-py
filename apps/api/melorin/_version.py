"""Single source of truth for the Melorin API version.

The canonical value is ``[project].version`` in ``apps/api/pyproject.toml``.
``app.version`` (and therefore OpenAPI ``info.version``) is derived from it so
bug reports, generated clients and release tags can never disagree.
"""

from __future__ import annotations

import re
from importlib import metadata
from pathlib import Path

_DIST_NAME = "melorin-api"
_PYPROJECT = Path(__file__).resolve().parents[1] / "pyproject.toml"


def _from_pyproject() -> str | None:
    try:
        text = _PYPROJECT.read_text(encoding="utf-8")
    except OSError:
        return None
    m = re.search(r'(?ms)^\[project\].*?^version\s*=\s*"([^"]+)"', text)
    return m.group(1) if m else None


def get_version() -> str:
    # Source checkout (dev/tests/CI) wins so a stale installed dist can't drift.
    v = _from_pyproject()
    if v:
        return v
    try:
        return metadata.version(_DIST_NAME)
    except metadata.PackageNotFoundError:
        return "0.0.0+unknown"


__version__ = get_version()
