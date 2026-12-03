"""Everything the engine needs, as a plain value object so tests (and one-off containers) never depend on the global settings."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from melorin.backup.errors import BackupError


@dataclass(frozen=True)
class BackupConfig:
    database_url: str
    storage_dir: Path
    backup_dir: Path
    recipient_file: Path | None = None
    encryption_key: str = ""
    encryption_key_previous: tuple[str, ...] = ()
    include_keys: bool = True
    jwt_secret: str = ""
    retention_days: int = 30
    keep_min: int = 7
    safety_retention_days: int = 14
    safety_keep_min: int = 2
    offsite_uri: str = ""
    redis_url: str = ""
    project_root: Path | None = None  # where alembic.ini lives; default = parent of the melorin package

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> BackupConfig:
        """Read the engine's own ``MELORIN_*`` variables straight from the environment.

        Deliberately NOT through ``melorin.core.config.Settings``: disaster recovery must work on a machine whose application settings
        are incomplete or broken (a restore drill runner has no JWT secret, a new server has no bot tokens yet). The defaults below are
        the same as ``Settings``; ``tests/contracts/test_backup_config_defaults.py`` keeps them from drifting.
        """
        env = os.environ if environ is None else environ

        def get(name: str, default: str = "") -> str:
            return env.get("MELORIN_" + name, default).strip()

        def number(name: str, default: int) -> int:
            raw = get(name)
            try:
                return int(raw) if raw else default
            except ValueError as exc:
                raise BackupError(f"MELORIN_{name} must be a whole number", code="bad_config") from exc

        previous = tuple(k.strip() for k in get("ENCRYPTION_KEY_PREVIOUS").split(",") if k.strip())
        recipient = get("BACKUP_RECIPIENT_FILE")
        return cls(
            database_url=get("DATABASE_URL"),
            storage_dir=Path(get("STORAGE_DIR", "./var/storage")),
            backup_dir=Path(get("BACKUP_DIR", "./var/backups")),
            recipient_file=Path(recipient) if recipient else None,
            encryption_key=get("ENCRYPTION_KEY"),
            encryption_key_previous=previous,
            jwt_secret=get("JWT_SECRET"),
            include_keys=get("BACKUP_INCLUDE_KEYS", "true").lower() not in {"0", "false", "no", "off"},
            retention_days=number("BACKUP_RETENTION_DAYS", 30),
            keep_min=number("BACKUP_KEEP_MIN", 7),
            offsite_uri=get("BACKUP_OFFSITE_URI"),
            redis_url=get("REDIS_URL", "redis://localhost:6379/0"),
        )

    def require_recipients(self) -> Path:
        path = self.recipient_file
        if path is None or not path.is_file() or path.stat().st_size == 0:
            raise BackupError("backup recipient file is missing or empty (MELORIN_BACKUP_RECIPIENT_FILE)", code="no_recipients")
        return path
