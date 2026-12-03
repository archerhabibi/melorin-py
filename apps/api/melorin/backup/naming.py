"""File naming of backup bundles: ``melorin-<UTC timestamp>-<label>.mbk.age`` plus two sidecars.

The timestamp is part of the NAME on purpose: age (RPO checks, retention, "newest backup") is read from the name, never from file
mtimes, which change when a file is copied or restored from off-site storage.
"""

from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass

LABELS = ("scheduled", "manual", "pre-update", "pre-restore")
BUNDLE_SUFFIX = ".mbk.age"
CHECKSUM_SUFFIX = ".sha256"
META_SUFFIX = ".meta.json"
PART_SUFFIX = ".part"

_NAME_RE = re.compile(r"^melorin-(?P<ts>\d{8}T\d{6}Z)-(?P<label>[a-z]+(?:-[a-z]+)*)\.mbk\.age$")
_TS_FORMAT = "%Y%m%dT%H%M%SZ"


@dataclass(frozen=True)
class ParsedName:
    name: str
    created_at: dt.datetime
    label: str


def stamp(moment: dt.datetime) -> str:
    return moment.astimezone(dt.UTC).strftime(_TS_FORMAT)


def bundle_name(created_at: dt.datetime, label: str) -> str:
    if label not in LABELS:
        raise ValueError(f"unknown backup label {label!r} (allowed: {', '.join(LABELS)})")
    return f"melorin-{stamp(created_at)}-{label}{BUNDLE_SUFFIX}"


def parse_bundle_name(name: str) -> ParsedName | None:
    """``None`` for anything that is not a bundle name (sidecars, ``.part`` files, foreign files)."""
    match = _NAME_RE.match(name)
    if match is None:
        return None
    try:
        created = dt.datetime.strptime(match["ts"], _TS_FORMAT).replace(tzinfo=dt.UTC)
    except ValueError:
        return None
    return ParsedName(name=name, created_at=created, label=match["label"])
