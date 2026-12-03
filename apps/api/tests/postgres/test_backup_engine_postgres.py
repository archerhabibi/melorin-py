"""Backup engine against a real PostgreSQL, real ``age``, real ``pg_dump`` and (for off-site) a real ``rclone`` local remote.

Runs only when ``TEST_PG_ADMIN_URL`` is set and the tools are installed; every test creates and drops its own scratch database.
"""

from __future__ import annotations

import asyncio
import dataclasses
import datetime as dt
import os
import shutil
import subprocess
import uuid
from pathlib import Path
from urllib.parse import urlparse

import asyncpg
import pytest

from melorin.backup import bundle, catalog, naming, offsite, service, tools
from melorin.backup.manifest import MEMBER_DB, MEMBER_KEYS, MEMBER_STORAGE, PublicMeta
from test_backup_core import _manifest

ADMIN_URL = os.environ.get("TEST_PG_ADMIN_URL")
_TOOLS = all(shutil.which(t) for t in ("age", "age-keygen", "pg_dump", "pg_restore", "createdb", "dropdb"))
pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not ADMIN_URL, reason="TEST_PG_ADMIN_URL not set"),
    pytest.mark.skipif(not _TOOLS, reason="age / PostgreSQL client tools are not installed"),
]

FERNET = "cGVyLWJhY2t1cC10ZXN0LWtleS0zMi1ieXRlcy1sb25nISE="  # shape of a Fernet key; the engine only stores/fingerprints it


def _plain(url: str) -> str:
    return url.replace("postgresql+asyncpg://", "postgresql://")


async def _admin(sql: str) -> None:
    conn = await asyncpg.connect(_plain(ADMIN_URL))
    try:
        await conn.execute(sql)
    finally:
        await conn.close()


@pytest.fixture
async def db_url():
    name = f"mel_bk_{uuid.uuid4().hex[:10]}"
    await _admin(f'create database "{name}"')
    parsed = urlparse(_plain(ADMIN_URL))
    url = parsed._replace(path=f"/{name}").geturl()
    conn = await asyncpg.connect(url)
    try:
        await conn.execute(
            """
            create table alembic_version (version_num varchar(32) primary key);
            insert into alembic_version values ('0001_test');
            create table users (id serial primary key, email text not null);
            create table orders (id serial primary key, user_id int references users(id), amount bigint not null);
            insert into users (email) select 'u' || g || '@example.com' from generate_series(1, 25) g;
            insert into orders (user_id, amount) select (g % 25) + 1, g * 1000 from generate_series(1, 60) g;
            """
        )
    finally:
        await conn.close()
    yield url
    await _admin(f'drop database if exists "{name}" with (force)')


@pytest.fixture
def keypair(tmp_path):
    identity = tmp_path / "identity.txt"
    subprocess.run(["age-keygen", "-o", str(identity)], check=True, capture_output=True)
    recipients = tmp_path / "recipients.txt"
    recipients.write_text(subprocess.run(["age-keygen", "-y", str(identity)], check=True, capture_output=True, text=True).stdout)
    return identity, recipients


@pytest.fixture
def cfg(tmp_path, db_url, keypair):
    storage = tmp_path / "storage"
    (storage / "ab").mkdir(parents=True)
    (storage / "ab" / "receipt-1").write_bytes(b"R1" * 500)
    (storage / "cd").mkdir()
    (storage / "cd" / "receipt-2").write_bytes(b"R2")
    return service.BackupConfig(
        database_url=db_url.replace("postgresql://", "postgresql+asyncpg://"),
        storage_dir=storage,
        backup_dir=tmp_path / "backups",
        recipients_file=keypair[1],
        retention_days=30,
        keep_min=3,
        include_keys=True,
        encryption_key=FERNET,
        encryption_key_previous=("old-key-1", "old-key-2"),
        app_version="9.9.9-test",
    )


async def _counts(url: str) -> dict[str, int]:
    conn = await asyncpg.connect(url)
    try:
        return {t: await conn.fetchval(f"select count(*) from {t}") for t in ("users", "orders", "alembic_version")}  # noqa: S608
    finally:
        await conn.close()


async def test_create_then_open_matches_the_live_database(cfg, keypair, tmp_path, db_url):
    outcome = await service.create_backup(cfg, label="manual")
    assert outcome.status == "succeeded", outcome.details
    path = Path(outcome.path)
    assert path.name.endswith("-manual.mbk.age") and path.stat().st_mode & 0o777 == 0o600
    for suffix in (naming.META_SUFFIX, naming.CHECKSUM_SUFFIX):
        assert path.with_name(path.name + suffix).stat().st_mode & 0o777 == 0o600

    entry = catalog.list_backups(cfg.backup_dir)[0]
    assert entry.complete and catalog.verify_checksum(entry) == outcome.sha256
    assert entry.meta.alembic_revision == "0001_test" and entry.meta.storage_files == 2 and entry.meta.keys_included

    out = tmp_path / "opened"
    manifest = await bundle.open_bundle(
        path, keypair[0], dest=out, write_members=frozenset({MEMBER_DB, MEMBER_STORAGE, MEMBER_KEYS}), timeout=60
    )
    assert manifest.db.row_counts == await _counts(db_url)  # exact, not approximate
    assert manifest.db.alembic_revision == "0001_test" and manifest.app_version == "9.9.9-test" and manifest.label == "manual"
    assert manifest.key_fingerprint and manifest.keys_included
    assert bundle.unpack_storage(out / MEMBER_STORAGE, tmp_path / "files") == 2
    assert (tmp_path / "files" / "ab" / "receipt-1").read_bytes() == b"R1" * 500
    assert '"old-key-2"' in (out / MEMBER_KEYS).read_text() and FERNET in (out / MEMBER_KEYS).read_text()
    pg_restore = tools.pg_client("pg_restore", None)
    listing = subprocess.run([pg_restore, "--list", str(out / MEMBER_DB)], check=True, capture_output=True, text=True).stdout
    assert "TABLE DATA public users" in listing and "TABLE DATA public orders" in listing


async def test_snapshot_is_consistent_while_the_shop_keeps_writing(cfg, keypair, tmp_path, db_url):
    stop = asyncio.Event()

    async def writer() -> None:
        conn = await asyncpg.connect(db_url)
        try:
            while not stop.is_set():
                await conn.execute("insert into orders (user_id, amount) values (1, 1)")
                await asyncio.sleep(0)
        finally:
            await conn.close()

    task = asyncio.create_task(writer())
    try:
        outcome = await service.create_backup(cfg, label="manual")
    finally:
        stop.set()
        await task
    assert outcome.status == "succeeded", outcome.details
    out = tmp_path / "opened"
    manifest = await bundle.open_bundle(Path(outcome.path), keypair[0], dest=out, write_members=frozenset({MEMBER_DB}), timeout=60)
    assert (await _counts(db_url))["orders"] > manifest.db.row_counts["orders"]  # the live DB moved on...
    scratch = f"mel_bk_scratch_{uuid.uuid4().hex[:8]}"
    await _admin(f'create database "{scratch}"')
    try:
        target = tools.parse_database_url(_plain(ADMIN_URL)).with_database(scratch)
        with tools.passfile(target, tmp_path) as pgpass:
            await tools.run(
                [tools.pg_client("pg_restore", None), "--no-owner", "--exit-on-error", f"--dbname={scratch}", str(out / MEMBER_DB)],
                env=tools.pg_env(target, pgpass),
                timeout=60,
                what="pg_restore",
            )
        restored = await _counts(_plain(ADMIN_URL).rsplit("/", 1)[0] + f"/{scratch}")
    finally:
        await _admin(f'drop database if exists "{scratch}" with (force)')
    assert restored == manifest.db.row_counts  # ...but the dump holds exactly what the manifest says


async def test_keys_are_left_out_when_disabled(cfg, keypair, tmp_path):
    outcome = await service.create_backup(dataclasses.replace(cfg, include_keys=False), label="manual")
    assert outcome.status == "succeeded" and "NOT included" in outcome.details
    entry = catalog.list_backups(cfg.backup_dir)[0]
    assert entry.meta.keys_included is False and entry.meta.key_fingerprint  # the fingerprint still lets a restore spot a key mismatch
    out = tmp_path / "o"
    manifest = await bundle.open_bundle(Path(outcome.path), keypair[0], dest=out, write_members=frozenset({MEMBER_KEYS}), timeout=60)
    assert manifest.components.keys is None and not (out / MEMBER_KEYS).exists()


async def test_second_backup_at_the_same_time_is_refused(cfg):
    with service._exclusive(cfg.backup_dir):
        outcome = await service.create_backup(cfg, label="manual")
    assert outcome.status == "failed" and "already running" in outcome.details
    assert [e for e in catalog.list_backups(cfg.backup_dir)] == []


async def test_missing_recipients_fails_before_touching_anything(cfg, tmp_path):
    outcome = await service.create_backup(dataclasses.replace(cfg, recipients_file=tmp_path / "nope.txt"), label="manual")
    assert outcome.status == "failed" and "recipients" in outcome.details and outcome.path is None
    empty = tmp_path / "empty.txt"
    empty.write_text("")
    assert (await service.create_backup(dataclasses.replace(cfg, recipients_file=empty), label="manual")).status == "failed"


async def test_failed_dump_leaves_no_partial_artifacts(cfg):
    broken = dataclasses.replace(
        cfg,
        database_url=cfg.database_url.replace("localhost", "127.0.0.1").rsplit("@", 1)[0].rsplit(":", 1)[0] + ":wrong@127.0.0.1:5432/nope",
    )
    outcome = await service.create_backup(broken, label="manual")
    assert outcome.status == "failed"
    leftovers = [p.name for p in cfg.backup_dir.iterdir() if p.name != ".lock"]
    assert leftovers == []  # no work dir, no .part, no half bundle


async def test_unknown_label_is_a_failed_outcome_not_an_exception(cfg):
    outcome = await service.create_backup(cfg, label="whenever")
    assert outcome.status == "failed" and "label" in outcome.details


async def test_retention_runs_after_a_successful_backup_and_honours_keep_min(cfg):
    now = service.utcnow()
    cfg.backup_dir.mkdir(parents=True)
    for days in (40, 50, 60):
        old = cfg.backup_dir / naming.bundle_name(now - dt.timedelta(days=days), "scheduled")
        old.write_bytes(b"old")
        digest = bundle.sha256_file(old)
        meta = PublicMeta.from_manifest(_manifest(created_at=now - dt.timedelta(days=days)), size=3, sha256=digest)
        old.with_name(old.name + naming.META_SUFFIX).write_bytes(meta.to_json())
        old.with_name(old.name + naming.CHECKSUM_SUFFIX).write_text(f"{digest}  {old.name}\n")
    outcome = await service.create_backup(dataclasses.replace(cfg, keep_min=2), label="scheduled", now=now)
    assert outcome.status == "succeeded" and len(outcome.pruned) == 2  # the 2 newest are protected: the fresh one and the 40-day one
    assert len([e for e in catalog.list_backups(cfg.backup_dir) if e.complete]) == 2


@pytest.mark.skipif(shutil.which("rclone") is None, reason="rclone is not installed")
async def test_offsite_copy_ok_then_failure_is_partial_not_failed(cfg, tmp_path):
    remote_dir = tmp_path / "remote"
    remote_dir.mkdir()
    ok = await service.create_backup(cfg, label="manual", remote=offsite.Offsite(uri=str(remote_dir), env={}))
    assert ok.status == "succeeded" and ok.offsite == "ok"
    names = sorted(p.name for p in remote_dir.iterdir())
    assert len(names) == 3 and names[0].endswith(".mbk.age")  # bundle + meta + sha256

    blocker = tmp_path / "a-file-not-a-dir"
    blocker.write_text("x")
    later = ok.created_at + dt.timedelta(seconds=5)
    bad = await service.create_backup(cfg, label="scheduled", remote=offsite.Offsite(uri=str(blocker / "sub"), env={}), now=later)
    assert bad.status == "partial" and bad.offsite == "failed" and "off-site copy failed" in bad.details
    assert bad.path and Path(bad.path).exists()  # the local copy is kept and recorded


@pytest.mark.skipif(shutil.which("rclone") is None, reason="rclone is not installed")
async def test_offsite_download_round_trip(cfg, tmp_path):
    remote_dir = tmp_path / "remote"
    remote_dir.mkdir()
    remote = offsite.Offsite(uri=str(remote_dir), env={})
    outcome = await service.create_backup(cfg, label="manual", remote=remote)
    name = Path(outcome.path).name
    assert name in await offsite.list_names(remote)
    fetched = await offsite.download(remote, name, tmp_path / "fetched")
    assert bundle.sha256_file(fetched) == outcome.sha256
    assert catalog.verify_checksum(catalog.list_backups(tmp_path / "fetched")[0]) == outcome.sha256
