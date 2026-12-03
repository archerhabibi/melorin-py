"""The two descriptions of a backup.

* ``Manifest`` lives INSIDE the encrypted bundle (first tar member). It is the authority a restore trusts: component hashes, the
  schema revision, row counts for the post-restore integrity check, the encryption-key fingerprint.
* ``PublicMeta`` is the unencrypted ``<bundle>.meta.json`` sidecar. The server holds only the age PUBLIC key and cannot open its own
  backups, so listing and the admin panel work from this file. It carries nothing secret and nothing business-sensitive (no row counts,
  no database name, no key material).
"""

from __future__ import annotations

import datetime as dt
import hashlib
import re
from typing import Final, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from melorin.backup.errors import BackupCompatibilityError, BackupIntegrityError

FORMAT: Final = "melorin-backup"
FORMAT_VERSION = 1

# Fixed member names of the bundle's tar. A restore accepts exactly these and nothing else.
MEMBER_MANIFEST = "manifest.json"
MEMBER_DB = "db.dump"
MEMBER_STORAGE = "storage.tar"
MEMBER_KEYS = "keys.json"

_SHA256 = re.compile(r"^[0-9a-f]{64}$")


class Component(BaseModel):
    model_config = ConfigDict(extra="ignore")

    member: str
    size: int = Field(ge=0)
    sha256: str

    @field_validator("sha256")
    @classmethod
    def _hex(cls, value: str) -> str:
        if not _SHA256.match(value):
            raise ValueError("sha256 must be 64 lowercase hex characters")
        return value


class StorageComponent(Component):
    files: int = Field(ge=0)  # regular files packed
    bytes: int = Field(ge=0)  # their total size (the tar's own size is ``size``)


class DbInfo(BaseModel):
    model_config = ConfigDict(extra="ignore")

    name: str
    server_version: str
    dump_client_major: int
    alembic_revision: str | None
    tables: int = Field(ge=0)
    size_bytes: int = Field(ge=0)
    row_counts: dict[str, int]  # exact ``count(*)`` per public table, taken in the SAME snapshot as the dump


class Components(BaseModel):
    model_config = ConfigDict(extra="ignore")

    db: Component
    storage: StorageComponent
    keys: Component | None = None


class Manifest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    format: Literal["melorin-backup"] = FORMAT
    format_version: int
    id: str
    created_at: dt.datetime
    label: str
    app_version: str
    db: DbInfo
    components: Components
    key_fingerprint: str | None = None  # of the CURRENT Fernet key; ``None`` when the install runs on the derived dev key
    keys_included: bool = False

    def to_json(self) -> bytes:
        return self.model_dump_json(indent=2).encode()

    @classmethod
    def from_json(cls, raw: bytes) -> Manifest:
        try:
            manifest = cls.model_validate_json(raw)
        except ValueError as exc:  # pydantic's ValidationError is a ValueError
            raise BackupIntegrityError(f"manifest.json is invalid: {exc}") from exc
        if manifest.format_version > FORMAT_VERSION:
            raise BackupCompatibilityError(
                f"this backup uses format version {manifest.format_version}; this Melorin understands up to {FORMAT_VERSION}. Update Melorin first."
            )
        if manifest.format_version < 1:
            raise BackupIntegrityError("manifest.json has an invalid format_version")
        return manifest


class PublicMeta(BaseModel):
    """Unencrypted sidecar. Everything here may be read by the S3 provider without harm."""

    model_config = ConfigDict(extra="ignore")

    format: Literal["melorin-backup"] = FORMAT
    format_version: int
    id: str
    created_at: dt.datetime
    label: str
    app_version: str
    alembic_revision: str | None
    server_version: str
    size: int = Field(ge=0)  # the encrypted bundle
    sha256: str  # of the encrypted bundle
    db_size_bytes: int = Field(ge=0)
    storage_files: int = Field(ge=0)
    keys_included: bool
    key_fingerprint: str | None = None

    def to_json(self) -> bytes:
        return self.model_dump_json(indent=2).encode()

    @classmethod
    def from_manifest(cls, manifest: Manifest, *, size: int, sha256: str) -> PublicMeta:
        return cls(
            format_version=manifest.format_version,
            id=manifest.id,
            created_at=manifest.created_at,
            label=manifest.label,
            app_version=manifest.app_version,
            alembic_revision=manifest.db.alembic_revision,
            server_version=manifest.db.server_version,
            size=size,
            sha256=sha256,
            db_size_bytes=manifest.db.size_bytes,
            storage_files=manifest.components.storage.files,
            keys_included=manifest.keys_included,
            key_fingerprint=manifest.key_fingerprint,
        )


def key_fingerprint(key: str) -> str:
    """Short, non-reversible identifier of a Fernet key (64 bits of a domain-separated SHA-256). Lets a restore tell whether the key on
    this host is the one the backup was made with, without the backup or its sidecar ever containing key material."""
    return hashlib.sha256(b"melorin-backup-key-fingerprint:" + key.encode()).hexdigest()[:16]
