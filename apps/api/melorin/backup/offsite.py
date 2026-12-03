"""Off-site copy through rclone. The caller (the worker job) resolves the S3 settings; this module only moves files."""

from __future__ import annotations

import datetime as dt
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from melorin.backup import catalog, naming, tools

_TIMEOUT = 900.0


@dataclass(frozen=True)
class Offsite:
    uri: str  # e.g. ``:s3:bucket/prefix`` (rclone connection-string style) or ``remote:path``
    env: Mapping[str, str]  # RCLONE_* variables; may carry credentials, so it is never logged

    def _env(self) -> dict[str, str]:
        import os

        return {"PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"), "HOME": os.environ.get("HOME", "/tmp"), **self.env}  # noqa: S108

    def _target(self, name: str) -> str:
        return f"{self.uri.rstrip('/')}/{name}"


async def upload(remote: Offsite, files: Sequence[Path]) -> None:
    """Copy bundle first, sidecars after: a remote listing therefore never shows a sidecar without its bundle."""
    rclone = tools.require_tool("rclone")
    for path in files:
        await tools.run(
            [rclone, "copyto", str(path), remote._target(path.name)],
            env=remote._env(),
            timeout=_TIMEOUT,
            what=f"rclone upload of {path.name}",
        )


async def list_names(remote: Offsite) -> list[str]:
    rclone = tools.require_tool("rclone")
    _, out, _ = await tools.run([rclone, "lsf", "--files-only", remote.uri], env=remote._env(), timeout=120.0, what="rclone listing")
    return sorted(line.strip() for line in out.splitlines() if line.strip())


async def download(remote: Offsite, name: str, dest_dir: Path) -> Path:
    """Fetch one bundle with its sidecars (the sidecars are best effort: a bundle is still restorable without them)."""
    rclone = tools.require_tool("rclone")
    dest_dir.mkdir(parents=True, exist_ok=True)
    target = dest_dir / name
    await tools.run(
        [rclone, "copyto", remote._target(name), str(target)], env=remote._env(), timeout=_TIMEOUT, what=f"rclone download of {name}"
    )
    for suffix in (naming.CHECKSUM_SUFFIX, naming.META_SUFFIX):
        await tools.run(
            [rclone, "copyto", remote._target(name + suffix), str(dest_dir / (name + suffix))],
            env=remote._env(),
            timeout=120.0,
            what=f"rclone download of {name}{suffix}",
            check=False,
        )
    return target


async def prune(remote: Offsite, *, now: dt.datetime, retention_days: int, keep_min: int) -> list[str]:
    """The same retention rule as the local directory, applied to the remote. Returns the bundle names that were deleted."""
    rclone = tools.require_tool("rclone")
    names = await list_names(remote)
    present = set(names)
    items: list[tuple[str, dt.datetime]] = []
    for name in names:
        parsed = naming.parse_bundle_name(name)
        if parsed is not None and name + naming.CHECKSUM_SUFFIX in present:  # only finished uploads count
            items.append((name, parsed.created_at))
    deleted = catalog.names_to_prune(items, now=now, retention_days=retention_days, keep_min=keep_min)
    for name in deleted:
        for suffix in ("", naming.META_SUFFIX, naming.CHECKSUM_SUFFIX):
            if name + suffix in present:
                await tools.run(
                    [rclone, "deletefile", remote._target(name + suffix)],
                    env=remote._env(),
                    timeout=120.0,
                    what=f"rclone delete of {name}{suffix}",
                )
    return deleted
