"""Building and opening a backup bundle.

A bundle is a tar stream, encrypted with age, of exactly these members in this order::

    manifest.json   authority for everything below (hashes, schema revision, row counts, key fingerprint)
    db.dump         ``pg_dump --format=custom`` taken inside an exported snapshot
    storage.tar     the uploaded files (receipts ...) as a plain tar
    keys.json       optional: the Fernet key(s) the database secrets are encrypted with

The tar is streamed straight into ``age``; no unencrypted copy of the whole bundle ever exists on disk.
"""

from __future__ import annotations

import asyncio
import datetime as dt
import hashlib
import hmac
import io
import json
import os
import tarfile
from dataclasses import dataclass
from pathlib import Path
from typing import IO, BinaryIO

from melorin.backup import naming, tools
from melorin.backup.errors import BackupIntegrityError
from melorin.backup.manifest import (
    FORMAT_VERSION,
    MEMBER_DB,
    MEMBER_KEYS,
    MEMBER_MANIFEST,
    MEMBER_STORAGE,
    Component,
    Components,
    DbInfo,
    Manifest,
    PublicMeta,
    StorageComponent,
)

_CHUNK = 1 << 20
_ALLOWED_MEMBERS = frozenset({MEMBER_MANIFEST, MEMBER_DB, MEMBER_STORAGE, MEMBER_KEYS})
_MAX_MANIFEST_BYTES = 8 * 1024 * 1024


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(_CHUNK):
            digest.update(chunk)
    return digest.hexdigest()


def fsync_dir(path: Path) -> None:
    """Make a rename/creation durable. Best effort: not every filesystem supports fsync on a directory."""
    try:
        fd = os.open(path, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)


# ---------------------------------------------------------------------------------------------------------------- storage tar
@dataclass(frozen=True)
class StorageStats:
    files: int
    bytes: int
    skipped: int  # symlinks / special files / files that vanished while packing (never expected in LocalStorage)


class _Limited:
    """Reads at most ``remaining`` bytes: a file that grows while it is being packed must not corrupt the tar."""

    def __init__(self, handle: BinaryIO, remaining: int) -> None:
        self._handle, self._remaining = handle, remaining

    def read(self, size: int = -1) -> bytes:
        if self._remaining <= 0:
            return b""
        want = self._remaining if size < 0 else min(size, self._remaining)
        data = self._handle.read(want)
        self._remaining -= len(data)
        return data


def pack_storage(root: Path, out: Path) -> StorageStats:
    """Pack every regular file under ``root`` into ``out`` (plain tar, relative names, mode 0600, no owner)."""
    files = total = skipped = 0
    with tarfile.open(out, "w", format=tarfile.PAX_FORMAT) as tar:
        if root.is_dir():
            for current, dirs, names in os.walk(root, followlinks=False):
                dirs.sort()
                for name in sorted(names):
                    path = Path(current) / name
                    try:
                        with path.open("rb") as handle:
                            info = os.fstat(handle.fileno())
                            if not os.path.isfile(path) or path.is_symlink():
                                skipped += 1
                                continue
                            member = tarfile.TarInfo(path.relative_to(root).as_posix())
                            member.size, member.mode, member.mtime = info.st_size, 0o600, int(info.st_mtime)
                            tar.addfile(member, _Limited(handle, info.st_size))
                    except FileNotFoundError:
                        skipped += 1
                        continue
                    files += 1
                    total += info.st_size
    return StorageStats(files=files, bytes=total, skipped=skipped)


def unpack_storage(archive: Path, dest: Path) -> int:
    """Extract a ``storage.tar`` into the (empty or new) ``dest``; returns the number of files. Only regular files with relative names
    that stay inside ``dest`` are accepted - anything else means the archive is not one this engine wrote."""
    dest.mkdir(parents=True, exist_ok=True)
    root = dest.resolve()
    count = 0
    with tarfile.open(archive, "r") as tar:
        for member in tar:
            if not member.isreg():
                raise BackupIntegrityError(f"storage.tar contains a non-regular entry: {member.name!r}")
            target = (root / member.name).resolve()
            if root not in target.parents:
                raise BackupIntegrityError(f"storage.tar entry escapes the storage directory: {member.name!r}")
            target.parent.mkdir(parents=True, exist_ok=True)
            source = tar.extractfile(member)
            if source is None:
                raise BackupIntegrityError(f"storage.tar entry cannot be read: {member.name!r}")
            with source, target.open("wb") as sink:
                while chunk := source.read(_CHUNK):
                    sink.write(chunk)
            target.chmod(0o600)
            count += 1
    return count


# --------------------------------------------------------------------------------------------------------------------- build
@dataclass(frozen=True)
class KeyMaterial:
    current: str
    previous: tuple[str, ...]

    def to_json(self) -> bytes:
        return json.dumps({"encryption_key": self.current, "encryption_key_previous": list(self.previous)}, indent=2).encode()


@dataclass(frozen=True)
class BuildInputs:
    created_at: dt.datetime
    label: str
    app_version: str
    db: DbInfo
    dump_path: Path
    storage_dir: Path
    work_dir: Path
    recipients_file: Path
    out_dir: Path
    key_fingerprint: str | None
    keys: KeyMaterial | None  # ``None`` => keys are NOT put in the bundle


@dataclass(frozen=True)
class BuiltBundle:
    path: Path
    manifest: Manifest
    meta: PublicMeta
    size: int
    sha256: str
    storage: StorageStats


def _add_bytes(tar: tarfile.TarFile, name: str, data: bytes, moment: dt.datetime) -> None:
    member = tarfile.TarInfo(name)
    member.size, member.mode, member.mtime = len(data), 0o600, int(moment.timestamp())
    tar.addfile(member, io.BytesIO(data))


def _add_file(tar: tarfile.TarFile, name: str, path: Path, moment: dt.datetime) -> None:
    member = tarfile.TarInfo(name)
    member.size, member.mode, member.mtime = path.stat().st_size, 0o600, int(moment.timestamp())
    with path.open("rb") as handle:
        tar.addfile(member, handle)


def _write_atomic(path: Path, data: bytes) -> None:
    tmp = path.with_name(path.name + naming.PART_SUFFIX)
    with tmp.open("wb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())
    tmp.chmod(0o600)
    tmp.replace(path)


async def build_bundle(inputs: BuildInputs, *, timeout: float) -> BuiltBundle:
    storage_tar = inputs.work_dir / MEMBER_STORAGE
    stats = await asyncio.to_thread(pack_storage, inputs.storage_dir, storage_tar)
    storage_sha, dump_sha = await asyncio.gather(
        asyncio.to_thread(sha256_file, storage_tar), asyncio.to_thread(sha256_file, inputs.dump_path)
    )
    keys_blob = inputs.keys.to_json() if inputs.keys else None
    manifest = Manifest(
        format_version=FORMAT_VERSION,
        id=naming.stamp(inputs.created_at),
        created_at=inputs.created_at,
        label=inputs.label,
        app_version=inputs.app_version,
        db=inputs.db,
        components=Components(
            db=Component(member=MEMBER_DB, size=inputs.dump_path.stat().st_size, sha256=dump_sha),
            storage=StorageComponent(
                member=MEMBER_STORAGE, size=storage_tar.stat().st_size, sha256=storage_sha, files=stats.files, bytes=stats.bytes
            ),
            keys=Component(member=MEMBER_KEYS, size=len(keys_blob), sha256=hashlib.sha256(keys_blob).hexdigest()) if keys_blob else None,
        ),
        key_fingerprint=inputs.key_fingerprint,
        keys_included=keys_blob is not None,
    )

    def produce(sink: BinaryIO) -> None:
        with tarfile.open(fileobj=sink, mode="w|", format=tarfile.PAX_FORMAT) as tar:
            _add_bytes(tar, MEMBER_MANIFEST, manifest.to_json(), inputs.created_at)
            _add_file(tar, MEMBER_DB, inputs.dump_path, inputs.created_at)
            _add_file(tar, MEMBER_STORAGE, storage_tar, inputs.created_at)
            if keys_blob is not None:
                _add_bytes(tar, MEMBER_KEYS, keys_blob, inputs.created_at)

    inputs.out_dir.mkdir(parents=True, exist_ok=True)
    final = inputs.out_dir / naming.bundle_name(inputs.created_at, inputs.label)
    if final.exists():
        raise BackupIntegrityError(f"{final.name} already exists; refusing to overwrite a backup")
    part = final.with_name(final.name + naming.PART_SUFFIX)
    await tools.age_encrypt(inputs.recipients_file, part, produce, timeout=timeout)
    part.chmod(0o600)
    with part.open("rb") as handle:
        os.fsync(handle.fileno())
    part.replace(final)
    fsync_dir(inputs.out_dir)

    digest = await asyncio.to_thread(sha256_file, final)
    size = final.stat().st_size
    meta = PublicMeta.from_manifest(manifest, size=size, sha256=digest)
    # The checksum sidecar is written LAST: a bundle without one is an unfinished backup and is never listed as usable.
    await asyncio.to_thread(_write_atomic, final.with_name(final.name + naming.META_SUFFIX), meta.to_json())
    await asyncio.to_thread(_write_atomic, final.with_name(final.name + naming.CHECKSUM_SUFFIX), f"{digest}  {final.name}\n".encode())
    fsync_dir(inputs.out_dir)
    return BuiltBundle(path=final, manifest=manifest, meta=meta, size=size, sha256=digest, storage=stats)


# --------------------------------------------------------------------------------------------------------------------- open
def _read_exact(stream: IO[bytes], limit: int) -> bytes:
    data = stream.read(limit + 1)
    if len(data) > limit:
        raise BackupIntegrityError("manifest.json is implausibly large")
    return data


def _consume(stream: BinaryIO, dest: Path | None, write_members: frozenset[str]) -> Manifest:
    manifest: Manifest | None = None
    seen: dict[str, tuple[int, str]] = {}
    with tarfile.open(fileobj=stream, mode="r|") as tar:
        for member in tar:
            name = member.name
            if name not in _ALLOWED_MEMBERS or not member.isreg():
                raise BackupIntegrityError(f"unexpected entry in the backup: {name!r}")
            if name in seen or (name == MEMBER_MANIFEST and manifest is not None):
                raise BackupIntegrityError(f"duplicate entry in the backup: {name!r}")
            source = tar.extractfile(member)
            if source is None:
                raise BackupIntegrityError(f"entry cannot be read: {name!r}")
            if name == MEMBER_MANIFEST:
                manifest = Manifest.from_json(_read_exact(source, _MAX_MANIFEST_BYTES))
                continue
            if manifest is None:
                raise BackupIntegrityError("manifest.json must be the first entry of a backup")
            digest, size = hashlib.sha256(), 0
            sink = (dest / name).open("wb") if dest is not None and name in write_members else None
            try:
                while chunk := source.read(_CHUNK):
                    digest.update(chunk)
                    size += len(chunk)
                    if sink is not None:
                        sink.write(chunk)
            finally:
                if sink is not None:
                    sink.close()
                    (dest / name).chmod(0o600)  # type: ignore[operator]
            seen[name] = (size, digest.hexdigest())
    if manifest is None:
        raise BackupIntegrityError("the backup holds no manifest.json (not a Melorin backup, or truncated)")
    declared = {c.member: c for c in (manifest.components.db, manifest.components.storage, manifest.components.keys) if c is not None}
    if set(seen) != set(declared):
        raise BackupIntegrityError(f"the backup's entries {sorted(seen)} do not match its manifest {sorted(declared)}")
    for member_name, component in declared.items():
        size, digest_hex = seen[member_name]
        if size != component.size or not hmac.compare_digest(digest_hex, component.sha256):
            raise BackupIntegrityError(f"{member_name} does not match the checksum recorded in its manifest (corrupt or tampered)")
    return manifest


async def open_bundle(
    bundle: Path, identity_file: Path, *, dest: Path | None, write_members: frozenset[str] = frozenset(), timeout: float
) -> Manifest:
    """Decrypt ``bundle`` and verify every member against its manifest. Members named in ``write_members`` are written to ``dest``;
    the rest are only hashed. Raises ``BackupIntegrityError`` / ``BackupToolError``; returns the verified manifest."""
    if dest is not None:
        dest.mkdir(parents=True, exist_ok=True)
    return await tools.age_decrypt(identity_file, bundle, lambda stream: _consume(stream, dest, write_members), timeout=timeout)
