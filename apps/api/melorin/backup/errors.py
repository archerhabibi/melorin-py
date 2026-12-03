"""Error types of the backup engine. Every failure the engine can anticipate is a ``BackupError`` with a message an operator can act on."""

from __future__ import annotations


class BackupError(RuntimeError):
    """Base class: the operation failed and nothing was left half-done that the engine could clean up."""


class BackupConfigError(BackupError):
    """A required setting, file or tool is missing or unusable (nothing was attempted)."""


class BackupToolError(BackupError):
    """An external tool (pg_dump, age, rclone ...) failed; the message carries the tail of its stderr, never a secret."""


class BackupIntegrityError(BackupError):
    """A checksum, size or structure check failed: the artifact is corrupt, truncated or was tampered with."""


class BackupCompatibilityError(BackupError):
    """The artifact is intact but cannot be restored here (newer format, newer schema, different encryption key ...)."""
