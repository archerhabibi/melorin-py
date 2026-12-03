"""Creating a backup end to end: consistent snapshot -> bundle -> off-site copy -> retention.

``create_backup`` is what the nightly job, the "back up now" button and ``python -m melorin.backup create`` all call, so they cannot
drift apart. It never raises for an operational failure; it returns a ``BackupOutcome`` the caller records.
"""

from __future__ import annotations

import contextlib
import datetime as dt
import fcntl
import logging
import os
import secrets
import shutil
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

import asyncpg

from melorin._version import __version__
from melorin.backup import bundle, catalog, naming, offsite, tools
from melorin.backup.errors import BackupConfigError, BackupError
from melorin.backup.manifest import DbInfo, key_fingerprint
from melorin.core.config import Settings, get_settings
from melorin.domain.timeutil import utcnow

log = logging.getLogger("melorin.backup")

_DUMP_TIMEOUT = 1800.0
_AGE_TIMEOUT = 1800.0
_MIN_FREE_HEADROOM = 64 * 1024 * 1024
Status = Literal["succeeded", "partial", "failed"]


@dataclass(frozen=True)
class BackupConfig:
    database_url: str
    storage_dir: Path
    backup_dir: Path
    recipients_file: Path
    retention_days: int
    keep_min: int
    include_keys: bool
    encryption_key: str
    encryption_key_previous: tuple[str, ...]
    app_version: str = __version__

    @classmethod
    def from_settings(cls, settings: Settings | None = None) -> BackupConfig:
        s = settings or get_settings()
        previous = tuple(k.strip() for k in s.encryption_key_previous.split(",") if k.strip())
        return cls(
            database_url=s.database_url,
            storage_dir=Path(s.storage_dir),
            backup_dir=Path(s.backup_dir),
            recipients_file=Path(s.backup_recipient_file) if s.backup_recipient_file else Path(),
            retention_days=s.backup_retention_days,
            keep_min=s.backup_keep_min,
            include_keys=s.backup_include_keys,
            encryption_key=s.encryption_key,
            encryption_key_previous=previous,
        )


@dataclass(frozen=True)
class BackupOutcome:
    status: Status
    created_at: dt.datetime
    label: str
    details: str
    path: str | None = None
    size: int | None = None
    sha256: str | None = None
    pruned: list[str] = field(default_factory=list)
    offsite: Literal["off", "ok", "failed"] = "off"


@contextlib.contextmanager
def _exclusive(directory: Path) -> Iterator[None]:
    """One backup at a time per directory, across processes (the nightly job, the web button and the CLI can all fire together)."""
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (directory / ".lock").open("w") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise BackupError("another backup is already running in this directory") from exc
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def _quote_ident(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _tree_bytes(root: Path) -> int:
    total = 0
    if root.is_dir():
        for current, _, names in os.walk(root, followlinks=False):
            for name in names:
                with contextlib.suppress(OSError):
                    total += (Path(current) / name).stat().st_size
    return total


def _validate(cfg: BackupConfig) -> tools.PgTarget:
    target = tools.parse_database_url(cfg.database_url)
    if (
        not str(cfg.recipients_file)
        or str(cfg.recipients_file) == "."
        or not cfg.recipients_file.is_file()
        or cfg.recipients_file.stat().st_size == 0
    ):
        raise BackupConfigError("the age recipients file (MELORIN_BACKUP_RECIPIENT_FILE) is missing or empty; backups are always encrypted")
    tools.require_tool("age")
    return target


async def _snapshot_dump(target: tools.PgTarget, dump_path: Path, work_dir: Path) -> DbInfo:
    """Dump the database and, inside the SAME exported snapshot, read everything the manifest records about it. The row counts are
    therefore exactly what a restore of this dump will contain (a count taken a moment later would drift on a live shop)."""
    conn = await asyncpg.connect(
        host=target.host,
        port=target.port,
        user=target.user,
        password=target.password,
        database=target.database,
        ssl=target.sslmode,
        timeout=30,
    )
    try:
        tx = conn.transaction(isolation="repeatable_read", readonly=True)
        await tx.start()
        try:
            await conn.execute("set local statement_timeout = '300s'")
            snapshot = await conn.fetchval("select pg_export_snapshot()")
            version_num = int(await conn.fetchval("show server_version_num"))
            server_version = str(await conn.fetchval("show server_version"))
            size_bytes = int(await conn.fetchval("select pg_database_size(current_database())"))
            revision = None
            if await conn.fetchval("select to_regclass('public.alembic_version') is not null"):
                revision = await conn.fetchval("select version_num from alembic_version limit 1")
            names = [r["tablename"] for r in await conn.fetch("select tablename from pg_tables where schemaname = 'public' order by 1")]
            counts = {n: int(await conn.fetchval(f"select count(*) from public.{_quote_ident(n)}")) for n in names}  # noqa: S608 - quoted identifier
            with tools.passfile(target, work_dir) as pgpass:
                await tools.run(
                    [
                        tools.pg_client("pg_dump", version_num),
                        "--format=custom",
                        "--no-owner",
                        f"--snapshot={snapshot}",
                        f"--file={dump_path}",
                    ],
                    env=tools.pg_env(target, pgpass),
                    timeout=_DUMP_TIMEOUT,
                    what="pg_dump",
                )
        finally:
            await tx.rollback()  # read-only: nothing to commit; releasing the snapshot is all that is needed
    finally:
        await conn.close(timeout=10)
    return DbInfo(
        name=target.database,
        server_version=server_version,
        dump_client_major=version_num // 10000,
        alembic_revision=str(revision) if revision is not None else None,
        tables=len(names),
        size_bytes=size_bytes,
        row_counts=counts,
    )


async def create_backup(
    cfg: BackupConfig, *, label: str = "scheduled", remote: offsite.Offsite | None = None, now: dt.datetime | None = None
) -> BackupOutcome:
    created = (now or utcnow()).replace(microsecond=0)
    try:
        naming.bundle_name(created, label)  # validates the label
        target = _validate(cfg)
        with _exclusive(cfg.backup_dir):
            local = await _create_local(cfg, target, label, created)
    except (BackupError, OSError, asyncpg.PostgresError, asyncpg.InterfaceError, TimeoutError, ValueError) as exc:
        log.error("backup failed: %s", exc)
        return BackupOutcome(status="failed", created_at=created, label=label, details=str(exc) or type(exc).__name__)

    built = local
    notes = [
        f"encrypted bundle verified (sha256 {built.sha256[:12]}…)",
        "encryption key included" if built.manifest.keys_included else "encryption key NOT included",
    ]
    status: Status = "succeeded"
    offsite_state: Literal["off", "ok", "failed"] = "off"
    pruned: list[str] = []
    if remote is not None:
        try:
            await offsite.upload(
                remote,
                [
                    built.path,
                    built.path.with_name(built.path.name + naming.META_SUFFIX),
                    built.path.with_name(built.path.name + naming.CHECKSUM_SUFFIX),
                ],
            )
            offsite_state = "ok"
            notes.append("copied off-site")
        except BackupError as exc:
            offsite_state, status = "failed", "partial"
            notes.append(f"local backup OK but the off-site copy failed: {exc}")
    else:
        notes.append("local only")
    try:
        pruned = catalog.prune(cfg.backup_dir, now=created, retention_days=cfg.retention_days, keep_min=cfg.keep_min)
        if remote is not None and offsite_state == "ok":
            pruned += await offsite.prune(remote, now=created, retention_days=cfg.retention_days, keep_min=cfg.keep_min)
    except (BackupError, OSError) as exc:  # a retention problem must never turn a good backup into a failed one
        notes.append(f"retention could not run: {exc}")
        log.warning("backup retention failed: %s", exc)
    return BackupOutcome(
        status=status,
        created_at=created,
        label=label,
        details="; ".join(notes),
        path=str(built.path),
        size=built.size,
        sha256=built.sha256,
        pruned=pruned,
        offsite=offsite_state,
    )


async def _create_local(cfg: BackupConfig, target: tools.PgTarget, label: str, created: dt.datetime) -> bundle.BuiltBundle:
    cfg.backup_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    work_dir = cfg.backup_dir / f"{catalog.WORKDIR_PREFIX}{naming.stamp(created)}-{secrets.token_hex(3)}"
    work_dir.mkdir(mode=0o700)
    try:
        needed = (await _estimate(cfg, target)) * 2 + _MIN_FREE_HEADROOM
        free = shutil.disk_usage(cfg.backup_dir).free
        if free < needed:
            raise BackupError(
                f"not enough free disk space in {cfg.backup_dir}: {free // 2**20} MiB free, about {needed // 2**20} MiB needed"
            )
        dump_path = work_dir / "db.dump"
        db = await _snapshot_dump(target, dump_path, work_dir)
        keys = bundle.KeyMaterial(cfg.encryption_key, cfg.encryption_key_previous) if cfg.include_keys and cfg.encryption_key else None
        built = await bundle.build_bundle(
            bundle.BuildInputs(
                created_at=created,
                label=label,
                app_version=cfg.app_version,
                db=db,
                dump_path=dump_path,
                storage_dir=cfg.storage_dir,
                work_dir=work_dir,
                recipients_file=cfg.recipients_file,
                out_dir=cfg.backup_dir,
                key_fingerprint=key_fingerprint(cfg.encryption_key) if cfg.encryption_key else None,
                keys=keys,
            ),
            timeout=_AGE_TIMEOUT,
        )
        entry = next((e for e in catalog.list_backups(cfg.backup_dir) if e.path == built.path), None)
        if entry is None:
            raise BackupError("the new backup is missing from the backup directory")
        catalog.verify_checksum(entry)
        return built
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)


async def _estimate(cfg: BackupConfig, target: tools.PgTarget) -> int:
    conn = await asyncpg.connect(
        host=target.host,
        port=target.port,
        user=target.user,
        password=target.password,
        database=target.database,
        ssl=target.sslmode,
        timeout=30,
    )
    try:
        db_bytes = int(await conn.fetchval("select pg_database_size(current_database())"))
    finally:
        await conn.close(timeout=10)
    import asyncio

    return db_bytes + await asyncio.to_thread(_tree_bytes, cfg.storage_dir)
