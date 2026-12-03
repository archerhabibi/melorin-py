"""The set of backups in a directory (local) or on a remote (off-site) and the retention rule over them.

Retention is deliberately conservative: it only ever deletes COMPLETE bundles that are older than ``retention_days`` AND are not among
the ``keep_min`` newest complete ones. A backup job that silently stops therefore never lets retention eat the last good copies.
"""

from __future__ import annotations

import contextlib
import datetime as dt
import shutil
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from melorin.backup import naming
from melorin.backup.errors import BackupIntegrityError
from melorin.backup.manifest import PublicMeta

_INCOMPLETE_GRACE = dt.timedelta(hours=24)
_WORKDIR_GRACE = dt.timedelta(hours=6)
WORKDIR_PREFIX = ".work-"


@dataclass(frozen=True)
class BackupEntry:
    name: str
    path: Path
    created_at: dt.datetime
    label: str
    size: int
    meta: PublicMeta | None
    recorded_sha256: str | None  # from the .sha256 sidecar

    @property
    def complete(self) -> bool:
        """Finished and describable: bundle + checksum sidecar + readable meta sidecar. Anything else is an interrupted backup."""
        return self.meta is not None and self.recorded_sha256 is not None


def _read_meta(path: Path) -> PublicMeta | None:
    try:
        return PublicMeta.model_validate_json(path.read_bytes())
    except (OSError, ValueError):
        return None


def _read_recorded_sha(path: Path) -> str | None:
    try:
        first = path.read_text().split()
    except OSError:
        return None
    return first[0] if first and len(first[0]) == 64 else None


def list_backups(directory: Path) -> list[BackupEntry]:
    """Newest first. Cheap: reads sidecars only, never hashes a bundle (use ``verify_checksum`` for that)."""
    entries: list[BackupEntry] = []
    if not directory.is_dir():
        return entries
    for item in directory.iterdir():
        parsed = naming.parse_bundle_name(item.name)
        if parsed is None or not item.is_file():
            continue
        entries.append(
            BackupEntry(
                name=item.name,
                path=item,
                created_at=parsed.created_at,
                label=parsed.label,
                size=item.stat().st_size,
                meta=_read_meta(item.with_name(item.name + naming.META_SUFFIX)),
                recorded_sha256=_read_recorded_sha(item.with_name(item.name + naming.CHECKSUM_SUFFIX)),
            )
        )
    return sorted(entries, key=lambda e: (e.created_at, e.name), reverse=True)


def verify_checksum(entry: BackupEntry) -> str:
    """Level-1 verification, possible WITHOUT the age identity: the file's SHA-256 equals both sidecars and its size matches."""
    from melorin.backup.bundle import sha256_file

    if entry.recorded_sha256 is None or entry.meta is None:
        raise BackupIntegrityError(f"{entry.name} is an unfinished backup (checksum or meta sidecar missing)")
    actual = sha256_file(entry.path)
    if actual != entry.recorded_sha256 or actual != entry.meta.sha256:
        raise BackupIntegrityError(f"{entry.name}: SHA-256 does not match the recorded checksum (corrupt or modified)")
    if entry.path.stat().st_size != entry.meta.size:
        raise BackupIntegrityError(f"{entry.name}: size differs from the recorded size")
    return actual


def names_to_prune(items: Sequence[tuple[str, dt.datetime]], *, now: dt.datetime, retention_days: int, keep_min: int) -> list[str]:
    """Which of the COMPLETE backups ``items`` (name, created_at) retention may delete."""
    newest_first = sorted(items, key=lambda item: (item[1], item[0]), reverse=True)
    protected = {name for name, _ in newest_first[: max(keep_min, 0)]}
    cutoff = now - dt.timedelta(days=retention_days)
    return [name for name, created in newest_first if name not in protected and created < cutoff]


def _delete_bundle(path: Path) -> None:
    for suffix in ("", naming.META_SUFFIX, naming.CHECKSUM_SUFFIX):
        path.with_name(path.name + suffix).unlink(missing_ok=True)


def prune(directory: Path, *, now: dt.datetime, retention_days: int, keep_min: int, dry_run: bool = False) -> list[str]:
    """Apply retention to the directory; returns the names that were (or, with ``dry_run``, would be) deleted. Also removes interrupted
    backups older than a day and leftover work directories of killed runs."""
    entries = list_backups(directory)
    complete = [(e.name, e.created_at) for e in entries if e.complete]
    doomed = set(names_to_prune(complete, now=now, retention_days=retention_days, keep_min=keep_min))
    doomed |= {e.name for e in entries if not e.complete and now - e.created_at > _INCOMPLETE_GRACE}
    by_name = {e.name: e for e in entries}
    for name in sorted(doomed):
        if not dry_run:
            _delete_bundle(by_name[name].path)
    if not dry_run and directory.is_dir():
        for item in directory.iterdir():
            age = now - dt.datetime.fromtimestamp(item.stat().st_mtime, dt.UTC)
            if item.name.startswith(WORKDIR_PREFIX) and item.is_dir() and age > _WORKDIR_GRACE:
                shutil.rmtree(item, ignore_errors=True)
            elif item.name.endswith(naming.PART_SUFFIX) and item.is_file() and age > _INCOMPLETE_GRACE:
                with contextlib.suppress(OSError):
                    item.unlink()
    return sorted(doomed)
