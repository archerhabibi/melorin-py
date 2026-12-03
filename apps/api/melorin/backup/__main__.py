"""``python -m melorin.backup`` - the command line of the backup engine.

create  [--label manual] [--no-offsite] [--json]   take a backup now (exit 0 ok, 3 local ok but off-site failed, 1 failed)
list    [--json]                                   backups in the backup directory, newest first
verify  FILE|latest [--identity AGE_IDENTITY]      checksum; with an identity also decrypt and check every member
prune   [--dry-run]                                apply retention
"""

from __future__ import annotations

import argparse
import asyncio
import dataclasses
import json
import os
import sys
import tempfile
from pathlib import Path

from melorin.backup import catalog, offsite, service, tools
from melorin.backup.errors import BackupError
from melorin.backup.manifest import MEMBER_DB
from melorin.core.config import get_settings
from melorin.domain.timeutil import utcnow

EXIT_OK, EXIT_FAILED, EXIT_PARTIAL = 0, 1, 3


def _remote_from_env() -> offsite.Offsite | None:
    uri = get_settings().backup_offsite_uri
    if not uri:
        return None
    return offsite.Offsite(uri=uri, env={k: v for k, v in os.environ.items() if k.startswith("RCLONE_")})


def _human(size: int) -> str:
    value = float(size)
    for unit in ("B", "KiB", "MiB", "GiB"):
        if value < 1024 or unit == "GiB":
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{size} B"


def _cmd_create(args: argparse.Namespace, cfg: service.BackupConfig) -> int:
    remote = None if args.no_offsite else _remote_from_env()
    outcome = asyncio.run(service.create_backup(cfg, label=args.label, remote=remote))
    if args.json:
        print(json.dumps(dataclasses.asdict(outcome), default=str))
    else:
        print(outcome.details, file=sys.stderr)
        if outcome.path:
            print(outcome.path)
    return {"succeeded": EXIT_OK, "partial": EXIT_PARTIAL}.get(outcome.status, EXIT_FAILED)


def _cmd_list(args: argparse.Namespace, cfg: service.BackupConfig) -> int:
    entries = catalog.list_backups(cfg.backup_dir)
    if args.json:
        print(
            json.dumps(
                [
                    {
                        "name": e.name,
                        "created_at": e.created_at.isoformat(),
                        "label": e.label,
                        "size": e.size,
                        "complete": e.complete,
                        "meta": json.loads(e.meta.to_json()) if e.meta else None,
                    }
                    for e in entries
                ]
            )
        )
        return EXIT_OK
    if not entries:
        print(f"no backups in {cfg.backup_dir}")
        return EXIT_OK
    for e in entries:
        meta = e.meta
        print(
            f"{e.name}  {_human(e.size):>10}  {e.label:<11} "
            f"{'complete' if e.complete else 'INCOMPLETE'}"
            + (f"  schema={meta.alembic_revision}  keys={'yes' if meta.keys_included else 'no'}" if meta else "")
        )
    return EXIT_OK


def _resolve(target: str, cfg: service.BackupConfig) -> catalog.BackupEntry:
    entries = catalog.list_backups(cfg.backup_dir)
    if target == "latest":
        complete = [e for e in entries if e.complete]
        if not complete:
            raise BackupError(f"no complete backup in {cfg.backup_dir}")
        return complete[0]
    path = Path(target)
    if not path.is_file():
        path = cfg.backup_dir / target
    for e in entries:
        if e.path == path:
            return e
    if path.is_file():
        # A file outside the backup directory (copied from off-site): read its sidecars where it lies.
        found = catalog.list_backups(path.parent)
        for e in found:
            if e.path == path:
                return e
    raise BackupError(f"backup not found: {target}")


async def _verify(entry: catalog.BackupEntry, identity: Path | None) -> list[str]:
    from melorin.backup import bundle

    lines = [f"checksum OK: {catalog.verify_checksum(entry)}"]
    if identity is None:
        lines.append("not decrypted (no age identity given): contents were not checked")
        return lines
    with tempfile.TemporaryDirectory(prefix=".verify-", dir=entry.path.parent) as scratch:
        dest = Path(scratch)
        manifest = await bundle.open_bundle(entry.path, identity, dest=dest, write_members=frozenset({MEMBER_DB}), timeout=1800)
        lines.append(
            f"decrypted; every member matches its manifest (format {manifest.format_version}, schema {manifest.db.alembic_revision})"
        )
        pg_restore = tools.pg_client("pg_restore", None)
        await tools.run(
            [pg_restore, "--list", str(dest / MEMBER_DB)], env={"PATH": os.environ.get("PATH", "")}, timeout=300, what="pg_restore --list"
        )
        lines.append(f"pg_restore can read the dump ({manifest.db.tables} tables, storage files: {manifest.components.storage.files})")
    return lines


def _cmd_verify(args: argparse.Namespace, cfg: service.BackupConfig) -> int:
    entry = _resolve(args.target, cfg)
    identity_arg = args.identity or get_settings().backup_identity_file
    identity = Path(identity_arg) if identity_arg else None
    for line in asyncio.run(_verify(entry, identity)):
        print(line)
    return EXIT_OK


def _cmd_prune(args: argparse.Namespace, cfg: service.BackupConfig) -> int:
    removed = catalog.prune(cfg.backup_dir, now=utcnow(), retention_days=cfg.retention_days, keep_min=cfg.keep_min, dry_run=args.dry_run)
    for name in removed:
        print(("would delete " if args.dry_run else "deleted ") + name)
    if not removed:
        print("nothing to prune")
    return EXIT_OK


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m melorin.backup")
    parser.add_argument("--dir", help="backup directory (default: MELORIN_BACKUP_DIR)")
    sub = parser.add_subparsers(dest="command", required=True)
    create = sub.add_parser("create")
    create.add_argument("--label", default="manual")
    create.add_argument("--no-offsite", action="store_true")
    create.add_argument("--json", action="store_true")
    listing = sub.add_parser("list")
    listing.add_argument("--json", action="store_true")
    verify = sub.add_parser("verify")
    verify.add_argument("target")
    verify.add_argument("--identity")
    prune = sub.add_parser("prune")
    prune.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    cfg = service.BackupConfig.from_settings()
    if args.dir:
        cfg = dataclasses.replace(cfg, backup_dir=Path(args.dir))
    handlers = {"create": _cmd_create, "list": _cmd_list, "verify": _cmd_verify, "prune": _cmd_prune}
    try:
        return handlers[args.command](args, cfg)
    except BackupError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_FAILED


if __name__ == "__main__":
    sys.exit(main())
