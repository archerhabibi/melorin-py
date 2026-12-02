"""Everything the engine needs, as a plain value object so tests (and one-off containers) never depend on the global settings."""

from __future__ import annotations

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
    retention_days: int = 30
    keep_min: int = 7
    safety_retention_days: int = 14
    safety_keep_min: int = 2
    offsite_uri: str = ""
    redis_url: str = ""
    project_root: Path | None = None  # where alembic.ini lives; default = parent of the melorin package

    @classmethod
    def from_settings(cls) -> BackupConfig:
        from melorin.core.config import get_settings  # imported lazily: tests build BackupConfig directly

        s = get_settings()
        previous = tuple(k.strip() for k in s.encryption_key_previous.split(",") if k.strip())
        return cls(
            database_url=s.database_url,
            storage_dir=Path(s.storage_dir),
            backup_dir=Path(s.backup_dir),
            recipient_file=Path(s.backup_recipient_file) if s.backup_recipient_file else None,
            encryption_key=s.encryption_key,
            encryption_key_previous=previous,
            include_keys=s.backup_include_keys,
            retention_days=s.backup_retention_days,
            keep_min=s.backup_keep_min,
            offsite_uri=s.backup_offsite_uri,
            redis_url=s.redis_url or "",
        )

    def require_recipients(self) -> Path:
        path = self.recipient_file
        if path is None or not path.is_file() or path.stat().st_size == 0:
            raise BackupError("backup recipient file is missing or empty (MELORIN_BACKUP_RECIPIENT_FILE)", code="no_recipients")
        return path
