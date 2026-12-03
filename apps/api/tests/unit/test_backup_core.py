"""Backup engine, pure parts: naming, manifest/meta, retention, catalog, storage tar, URL/passfile helpers, age streaming."""

from __future__ import annotations

import datetime as dt
import io
import json
import shutil
import tarfile
from pathlib import Path

import pytest

from melorin.backup import bundle, catalog, naming, tools
from melorin.backup.errors import BackupCompatibilityError, BackupConfigError, BackupIntegrityError, BackupToolError
from melorin.backup.manifest import (
    FORMAT_VERSION,
    Component,
    Components,
    DbInfo,
    Manifest,
    PublicMeta,
    StorageComponent,
    key_fingerprint,
)

NOW = dt.datetime(2026, 12, 3, 12, 0, 0, tzinfo=dt.UTC)
SHA = "a" * 64
needs_age = pytest.mark.skipif(shutil.which("age") is None or shutil.which("age-keygen") is None, reason="age is not installed")


def _manifest(**over) -> Manifest:
    base = dict(
        format_version=FORMAT_VERSION,
        id="20261203T120000Z",
        created_at=NOW,
        label="manual",
        app_version="1.2.3",
        db=DbInfo(
            name="melorin_prod",
            server_version="16.3",
            dump_client_major=16,
            alembic_revision="0001_x",
            tables=2,
            size_bytes=1234,
            row_counts={"users": 41, "orders": 977},
        ),
        components=Components(
            db=Component(member="db.dump", size=10, sha256=SHA),
            storage=StorageComponent(member="storage.tar", size=20, sha256=SHA, files=3, bytes=9),
        ),
        key_fingerprint="0123456789abcdef",
        keys_included=True,
    )
    base.update(over)
    return Manifest(**base)


# ------------------------------------------------------------------------------------------------------------------ naming
def test_bundle_name_round_trip():
    name = naming.bundle_name(NOW, "pre-update")
    assert name == "melorin-20261203T120000Z-pre-update.mbk.age"
    parsed = naming.parse_bundle_name(name)
    assert parsed is not None and parsed.created_at == NOW and parsed.label == "pre-update"


@pytest.mark.parametrize(
    "name",
    [
        "melorin-20261203T120000Z-manual.mbk.age.sha256",
        "melorin-20261203T120000Z-manual.mbk.age.part",
        "melorin-20261203T120000Z-manual.dump.age",
        "melorin-20261303T120000Z-manual.mbk.age",  # month 13
        "other-20261203T120000Z-manual.mbk.age",
        "melorin-20261203T120000Z-.mbk.age",
    ],
)
def test_parse_rejects_non_bundles(name):
    assert naming.parse_bundle_name(name) is None


def test_unknown_label_is_refused():
    with pytest.raises(ValueError):
        naming.bundle_name(NOW, "nightly; rm -rf")


# ----------------------------------------------------------------------------------------------------------------- manifest
def test_manifest_round_trip_and_public_meta_leaks_nothing_sensitive():
    manifest = _manifest()
    assert Manifest.from_json(manifest.to_json()) == manifest
    meta_json = PublicMeta.from_manifest(manifest, size=99, sha256=SHA).to_json().decode()
    for secret in ("melorin_prod", "row_counts", "users", "orders", "977"):
        assert secret not in meta_json  # database name and business row counts stay inside the encrypted bundle
    assert json.loads(meta_json)["storage_files"] == 3


def test_manifest_rejects_newer_format_with_actionable_message():
    raw = json.loads(_manifest().to_json())
    raw["format_version"] = FORMAT_VERSION + 1
    with pytest.raises(BackupCompatibilityError, match="Update Melorin"):
        Manifest.from_json(json.dumps(raw).encode())


@pytest.mark.parametrize(
    "breaker", [lambda m: m["components"]["db"].update(sha256="xyz"), lambda m: m.pop("db"), lambda m: m.update(format="other")]
)
def test_manifest_rejects_malformed(breaker):
    raw = json.loads(_manifest().to_json())
    breaker(raw)
    with pytest.raises(BackupIntegrityError):
        Manifest.from_json(json.dumps(raw).encode())


def test_manifest_ignores_unknown_fields_from_a_newer_minor():
    raw = json.loads(_manifest().to_json())
    raw["future_field"] = {"x": 1}
    assert Manifest.from_json(json.dumps(raw).encode()).id == "20261203T120000Z"


def test_key_fingerprint_is_stable_short_and_key_dependent():
    a, b = key_fingerprint("key-A"), key_fingerprint("key-B")
    assert a == key_fingerprint("key-A") and a != b and len(a) == 16
    assert "key-A" not in a


# ---------------------------------------------------------------------------------------------------------------- retention
def _items(*days_old: int) -> list[tuple[str, dt.datetime]]:
    return [(f"b{d}", NOW - dt.timedelta(days=d)) for d in days_old]


def test_retention_deletes_only_old_and_never_below_keep_min():
    items = _items(0, 1, 2, 31, 40, 90)
    assert catalog.names_to_prune(items, now=NOW, retention_days=30, keep_min=3) == ["b31", "b40", "b90"]
    # keep_min larger than what is old: the old ones survive (backups silently stopped -> do not eat the last good copies)
    assert catalog.names_to_prune(items, now=NOW, retention_days=30, keep_min=6) == []
    assert catalog.names_to_prune(items, now=NOW, retention_days=30, keep_min=5) == ["b90"]


def test_retention_with_nothing_old_deletes_nothing():
    assert catalog.names_to_prune(_items(0, 1, 2), now=NOW, retention_days=30, keep_min=1) == []


# ------------------------------------------------------------------------------------------------------------------ catalog
def _fake_backup(directory: Path, created: dt.datetime, label: str = "scheduled", *, complete: bool = True, payload: bytes = b"x") -> Path:
    path = directory / naming.bundle_name(created, label)
    path.write_bytes(payload)
    if complete:
        digest = bundle.sha256_file(path)
        meta = PublicMeta.from_manifest(_manifest(created_at=created, label=label), size=len(payload), sha256=digest)
        path.with_name(path.name + naming.META_SUFFIX).write_bytes(meta.to_json())
        path.with_name(path.name + naming.CHECKSUM_SUFFIX).write_text(f"{digest}  {path.name}\n")
    return path


def test_list_is_newest_first_and_flags_unfinished(tmp_path):
    _fake_backup(tmp_path, NOW - dt.timedelta(days=2))
    newest = _fake_backup(tmp_path, NOW)
    unfinished = _fake_backup(tmp_path, NOW - dt.timedelta(days=1), complete=False)
    (tmp_path / "notes.txt").write_text("not a backup")
    entries = catalog.list_backups(tmp_path)
    assert [e.path for e in entries][0] == newest
    assert [e.complete for e in entries if e.path == unfinished] == [False]
    assert len(entries) == 3


def test_list_of_missing_directory_is_empty(tmp_path):
    assert catalog.list_backups(tmp_path / "nope") == []


def test_verify_checksum_detects_corruption(tmp_path):
    path = _fake_backup(tmp_path, NOW, payload=b"original bytes")
    entry = catalog.list_backups(tmp_path)[0]
    assert catalog.verify_checksum(entry) == bundle.sha256_file(path)
    path.write_bytes(b"original bytez")
    with pytest.raises(BackupIntegrityError, match="does not match"):
        catalog.verify_checksum(catalog.list_backups(tmp_path)[0])


def test_verify_checksum_refuses_unfinished_backup(tmp_path):
    _fake_backup(tmp_path, NOW, complete=False)
    with pytest.raises(BackupIntegrityError, match="unfinished"):
        catalog.verify_checksum(catalog.list_backups(tmp_path)[0])


def test_prune_removes_bundle_with_both_sidecars_and_keeps_recent(tmp_path):
    old = _fake_backup(tmp_path, NOW - dt.timedelta(days=60))
    keep = [_fake_backup(tmp_path, NOW - dt.timedelta(days=d)) for d in (0, 1, 2)]
    removed = catalog.prune(tmp_path, now=NOW, retention_days=30, keep_min=3)
    assert removed == [old.name]
    assert (
        not old.exists()
        and not old.with_name(old.name + naming.META_SUFFIX).exists()
        and not old.with_name(old.name + naming.CHECKSUM_SUFFIX).exists()
    )
    assert all(p.exists() for p in keep)


def test_prune_dry_run_changes_nothing(tmp_path):
    old = _fake_backup(tmp_path, NOW - dt.timedelta(days=60))
    _fake_backup(tmp_path, NOW)
    assert catalog.prune(tmp_path, now=NOW, retention_days=30, keep_min=1, dry_run=True) == [old.name]
    assert old.exists()


def test_prune_drops_day_old_unfinished_backups_but_not_fresh_ones(tmp_path):
    stale = _fake_backup(tmp_path, NOW - dt.timedelta(days=2), complete=False)
    fresh = _fake_backup(tmp_path, NOW - dt.timedelta(hours=1), complete=False)
    _fake_backup(tmp_path, NOW)
    removed = catalog.prune(tmp_path, now=NOW, retention_days=30, keep_min=1)
    assert removed == [stale.name] and not stale.exists() and fresh.exists()


# ----------------------------------------------------------------------------------------------------------------- storage tar
def test_pack_and_unpack_storage_round_trip(tmp_path):
    root = tmp_path / "storage"
    (root / "ab").mkdir(parents=True)
    (root / "ab" / "one").write_bytes(b"1" * 100)
    (root / "cd").mkdir()
    (root / "cd" / "two").write_bytes(b"two")
    archive = tmp_path / "storage.tar"
    stats = bundle.pack_storage(root, archive)
    assert (stats.files, stats.bytes, stats.skipped) == (2, 103, 0)
    out = tmp_path / "restored"
    assert bundle.unpack_storage(archive, out) == 2
    assert (out / "ab" / "one").read_bytes() == b"1" * 100 and (out / "cd" / "two").read_bytes() == b"two"
    assert (out / "ab" / "one").stat().st_mode & 0o777 == 0o600


def test_pack_storage_skips_symlinks_and_handles_missing_root(tmp_path):
    root = tmp_path / "storage"
    root.mkdir()
    (root / "real").write_bytes(b"data")
    (root / "link").symlink_to(tmp_path / "elsewhere")
    stats = bundle.pack_storage(root, tmp_path / "a.tar")
    assert (stats.files, stats.skipped) == (1, 1)
    empty = bundle.pack_storage(tmp_path / "does-not-exist", tmp_path / "b.tar")
    assert (empty.files, empty.bytes) == (0, 0)


def _tar_with(path: Path, name: str, *, kind: bytes = tarfile.REGTYPE, data: bytes = b"x", linkname: str = "") -> None:
    with tarfile.open(path, "w") as tar:
        info = tarfile.TarInfo(name)
        info.type, info.size, info.linkname = kind, (len(data) if kind == tarfile.REGTYPE else 0), linkname
        tar.addfile(info, io.BytesIO(data) if kind == tarfile.REGTYPE else None)


@pytest.mark.parametrize("name", ["../evil", "/etc/evil", "ab/../../evil"])
def test_unpack_storage_refuses_path_escape(tmp_path, name):
    archive = tmp_path / "s.tar"
    _tar_with(archive, name)
    with pytest.raises(BackupIntegrityError):
        bundle.unpack_storage(archive, tmp_path / "out")
    assert not (tmp_path / "evil").exists()


@pytest.mark.parametrize("kind", [tarfile.SYMTYPE, tarfile.DIRTYPE, tarfile.FIFOTYPE])
def test_unpack_storage_refuses_non_regular_members(tmp_path, kind):
    archive = tmp_path / "s.tar"
    _tar_with(archive, "ab/entry", kind=kind, linkname="/etc/passwd")
    with pytest.raises(BackupIntegrityError, match="non-regular"):
        bundle.unpack_storage(archive, tmp_path / "out")


# ------------------------------------------------------------------------------------------------------------------ tools
def test_parse_database_url_variants():
    t = tools.parse_database_url("postgresql+asyncpg://us%40er:p%3Ass@db.internal:6543/melorin?sslmode=require")
    assert (t.host, t.port, t.user, t.password, t.database, t.sslmode) == ("db.internal", 6543, "us@er", "p:ss", "melorin", "require")
    assert tools.parse_database_url("postgres://u:p@h/d").port == 5432


@pytest.mark.parametrize(
    "url",
    [
        "sqlite+aiosqlite:///./var/x.db",
        "postgresql://u@h/d",
        "postgresql://u:p@h/",
        "postgresql://u:p@h/d?sslmode=bogus",
        "mysql://u:p@h/d",
    ],
)
def test_parse_database_url_rejects_unusable(url):
    with pytest.raises(BackupConfigError):
        tools.parse_database_url(url)


def test_passfile_is_private_escaped_and_removed(tmp_path):
    target = tools.PgTarget("h", 5432, "u:ser", "pa\\ss:word", "d")
    with tools.passfile(target, tmp_path) as path:
        assert path.stat().st_mode & 0o777 == 0o600
        assert path.read_text().strip() == "h:5432:*:u\\:ser:pa\\\\ss\\:word"
    assert not path.exists()
    env = tools.pg_env(target, path)
    assert "pa\\ss:word" not in " ".join(env.values())  # never in the environment either


def test_pg_client_falls_back_to_path_and_errors_when_absent(monkeypatch):
    monkeypatch.setattr(tools.shutil, "which", lambda name: None)
    with pytest.raises(BackupConfigError, match="not installed"):
        tools.pg_client("pg_dump", None)


# ------------------------------------------------------------------------------------------------------------- age streaming
def _keypair(tmp_path: Path, name: str = "id") -> tuple[Path, Path]:
    import subprocess

    identity = tmp_path / f"{name}.txt"
    subprocess.run(["age-keygen", "-o", str(identity)], check=True, capture_output=True)
    recipients = tmp_path / f"{name}.pub"
    recipients.write_text(subprocess.run(["age-keygen", "-y", str(identity)], check=True, capture_output=True, text=True).stdout)
    return identity, recipients


@needs_age
async def test_age_stream_round_trip(tmp_path):
    identity, recipients = _keypair(tmp_path)
    payload = b"melorin" * 300_000  # ~2 MB: larger than a pipe buffer, so the producer/consumer really overlap
    out = tmp_path / "x.age"
    await tools.age_encrypt(recipients, out, lambda sink: sink.write(payload), timeout=30)
    assert out.read_bytes()[:21] == b"age-encryption.org/v1"
    got = await tools.age_decrypt(identity, out, lambda stream: stream.read(), timeout=30)
    assert got == payload


@needs_age
async def test_age_encrypt_failure_leaves_no_output(tmp_path):
    _, recipients = _keypair(tmp_path)
    out = tmp_path / "x.age"

    def boom(sink):
        sink.write(b"partial")
        raise OSError("disk exploded")

    with pytest.raises(OSError, match="disk exploded"):
        await tools.age_encrypt(recipients, out, boom, timeout=30)
    assert not out.exists()  # a truncated-but-valid-looking archive must never survive


@needs_age
async def test_age_decrypt_with_wrong_identity_reports_age_not_a_parser_error(tmp_path):
    identity, recipients = _keypair(tmp_path, "a")
    other, _ = _keypair(tmp_path, "b")
    out = tmp_path / "x.age"
    await tools.age_encrypt(recipients, out, lambda sink: sink.write(b"secret"), timeout=30)
    with pytest.raises(BackupToolError, match="could not decrypt"):
        await tools.age_decrypt(other, out, lambda stream: stream.read(), timeout=30)
    assert await tools.age_decrypt(identity, out, lambda stream: stream.read(), timeout=30) == b"secret"
