"""Bring a bundle that arrived without its sidecars into the catalog (a file copied from off-site storage onto a NEW server).

The bundle is fully decrypted and verified first; the sidecars are then rebuilt from its own manifest, so a bundle that cannot be
decrypted or does not match its manifest is never adopted.
"""

from __future__ import annotations

import datetime as dt
import shutil
from pathlib import Path

from melorin.backup import catalog
from melorin.backup.bundle import read_bundle
from melorin.backup.config import BackupConfig
from melorin.backup.create import _unique_name
from melorin.backup.errors import BackupError
from melorin.backup.manifest import public_meta


def adopt_bundle(cfg: BackupConfig, source: Path, identity: Path) -> catalog.BackupEntry:
    if not source.is_file():
        raise BackupError(f"bundle file not found: {source}", code="backup_not_found")
    contents = read_bundle(source, identity, dest=None, extract_storage=False)  # raises on any damage or wrong key
    manifest = contents.manifest
    sha = catalog.sha256_file(source)
    for entry in catalog.list_backups(cfg.backup_dir):
        if entry.meta.get("bundle_sha256") == sha and entry.bundle_present:
            return entry  # already in the catalog: importing twice is a no-op
    cfg.backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = f"{dt.datetime.fromisoformat(manifest.created_at):%Y%m%dT%H%M%SZ}"
    name = _unique_name(cfg.backup_dir, stamp)
    part = cfg.backup_dir / (name + ".part")
    shutil.copyfile(source, part)
    part.chmod(0o600)
    final = cfg.backup_dir / name
    part.replace(final)
    (cfg.backup_dir / (name + catalog.SUM_SUFFIX)).write_text(f"{sha}  {name}\n", encoding="utf-8")
    meta = public_meta(manifest, file_name=name, bundle_sha256=sha, bundle_size=final.stat().st_size)
    catalog.write_json_atomic(cfg.backup_dir / (name + catalog.META_SUFFIX), meta)
    return catalog.BackupEntry(name=name, path=final, meta=meta, bundle_present=True)
