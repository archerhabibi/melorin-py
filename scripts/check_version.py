#!/usr/bin/env python3
"""Release-version guard (PRE-010).

``melorin.__version__`` (apps/api/melorin/__init__.py) is the single source of truth. Every other place that carries a
version must equal it, otherwise bug reports, generated clients, image tags and the release tag describe different builds:

  * apps/api/pyproject.toml              [project].version
  * apps/*/package.json, packages/*/package.json, e2e/package.json   "version"
  * packages/api-client/openapi.json     info.version  (the committed OpenAPI snapshot)

When a tag is given (``--tag v1.2.3``, or GITHUB_REF_NAME in a release job) it must be exactly ``v<version>``.

Exit code 0 = consistent, 1 = at least one mismatch (each is printed), 2 = a source could not be read.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SEMVER = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(-[0-9A-Za-z.-]+)?$")
PACKAGE_JSONS = (
    "apps/admin-web/package.json",
    "apps/store-web/package.json",
    "packages/api-client/package.json",
    "packages/web-kit/package.json",
    "e2e/package.json",
)


def canonical_version(root: Path = ROOT) -> str:
    text = (root / "apps/api/melorin/__init__.py").read_text(encoding="utf-8")
    match = re.search(r'^__version__\s*=\s*"([^"]+)"\s*$', text, re.MULTILINE)
    if not match:
        raise ValueError("apps/api/melorin/__init__.py has no `__version__ = \"X.Y.Z\"` line")
    return match.group(1)


def collect(root: Path = ROOT) -> dict[str, str]:
    """Every declared version keyed by where it lives (the canonical one first)."""
    found = {"apps/api/melorin/__init__.py (__version__)": canonical_version(root)}
    pyproject = tomllib.loads((root / "apps/api/pyproject.toml").read_text(encoding="utf-8"))
    found["apps/api/pyproject.toml"] = str(pyproject["project"]["version"])
    for rel in PACKAGE_JSONS:
        found[rel] = str(json.loads((root / rel).read_text(encoding="utf-8"))["version"])
    snapshot = json.loads((root / "packages/api-client/openapi.json").read_text(encoding="utf-8"))
    found["packages/api-client/openapi.json (info.version)"] = str(snapshot["info"]["version"])
    return found


def problems(found: dict[str, str], tag: str | None = None) -> list[str]:
    canonical_where, canonical = next(iter(found.items()))
    out = []
    if not SEMVER.match(canonical):
        out.append(f"{canonical_where} = {canonical!r} is not a SemVer version (X.Y.Z[-pre])")
    out += [f"{where} = {value!r}, expected {canonical!r}" for where, value in found.items() if value != canonical]
    if tag is not None and tag != f"v{canonical}":
        out.append(f"release tag {tag!r} does not match version {canonical!r} (expected v{canonical})")
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--tag", default=None, help="release tag to validate against the version (e.g. v1.0.0)")
    parser.add_argument("--print", dest="print_version", action="store_true", help="print the canonical version and exit")
    args = parser.parse_args(argv)
    try:
        found = collect()
    except (OSError, ValueError, KeyError, json.JSONDecodeError, tomllib.TOMLDecodeError) as exc:
        print(f"check_version: cannot read a version source: {exc}", file=sys.stderr)
        return 2
    if args.print_version:
        print(next(iter(found.values())))
        return 0
    tag = args.tag or (os.environ.get("GITHUB_REF_NAME") if os.environ.get("GITHUB_REF_TYPE") == "tag" else None)
    bad = problems(found, tag)
    for line in bad:
        print(f"check_version: {line}", file=sys.stderr)
    if bad:
        return 1
    print(f"check_version: OK ({next(iter(found.values()))}, {len(found)} sources)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
