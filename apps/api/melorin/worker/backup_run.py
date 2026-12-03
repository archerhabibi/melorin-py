"""``python -m melorin.worker.backup_run [--note TEXT]``: one backup right now, exactly as the scheduler would do it (history row,
off-site copy configured in the panel, admin notice). Used by ``melorin backup now`` and ``melorin update``.

Exit codes: 0 done, 3 the local backup is complete but the off-site copy failed, 1 failed, 4 another backup is already running.
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from pathlib import Path

from sqlalchemy import select

from melorin.core.db import session_factory
from melorin.kernel.models.system import BackupRun
from melorin.worker import jobs

_EXIT = {"succeeded": 0, "partial": 3, "failed": 1, None: 4}


async def _last_run() -> BackupRun | None:
    async with session_factory()() as session:
        return await session.scalar(select(BackupRun).where(BackupRun.target == "melorin").order_by(BackupRun.created_at.desc()).limit(1))


async def run(kind: str, note: str | None) -> int:
    status = await jobs.backup_job(kind=kind, note=note)
    if status is None:
        print("another backup is already running; try again when it finished", file=sys.stderr)
        return _EXIT[None]
    last = await _last_run()
    if status == "failed":
        print(f"backup failed: {(last.details if last else None) or 'see the log'}", file=sys.stderr)
    else:
        if status == "partial" and last:
            print(last.details, file=sys.stderr)
        print(f"backup {status}: {Path(last.location).name if last and last.location else '?'}")
    return _EXIT[status]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m melorin.worker.backup_run")
    parser.add_argument("--kind", choices=["manual", "pre-update"], default="manual")
    parser.add_argument("--note")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s %(message)s")
    return asyncio.run(run(args.kind, args.note))


if __name__ == "__main__":
    sys.exit(main())
