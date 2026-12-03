"""The scheduler against a database: queued requests, scheduled slots, recovery of interrupted rows."""

from __future__ import annotations

import datetime as dt
import stat

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from _db import open_schema_engine
from _jobs import patch_jobs
from melorin.core import backup_policy, integrations
from melorin.core.config import get_settings
from melorin.domain.backup_policy import BackupPolicy
from melorin.kernel.models.system import BackupRun
from melorin.worker import backup_main, jobs_backup

UTC = dt.timezone.utc


@pytest.fixture
async def maker(monkeypatch):
    async with open_schema_engine() as engine:
        m = async_sessionmaker(engine, expire_on_commit=False)
        patch_jobs(monkeypatch, "session_factory", lambda: m)
        yield m


@pytest.fixture
def script(maker, monkeypatch, tmp_path):
    """A fake backup script that records its arguments and kind, then prints an artifact path."""
    monkeypatch.setenv("MELORIN_PROJECT_ROOT", str(tmp_path))
    monkeypatch.setattr(get_settings(), "backup_dir", str(tmp_path / "backups"))
    monkeypatch.setattr(backup_main, "session_factory", jobs_backup.session_factory)

    async def no_s3(session):
        return {}

    monkeypatch.setattr(integrations, "get_backup_s3", no_s3)
    monkeypatch.setattr(integrations, "backup_s3_ready", lambda cfg: False)
    (tmp_path / "scripts").mkdir()
    sh = tmp_path / "scripts" / "backup_secure.sh"
    sh.write_text(f'#!/bin/sh\necho "$MELORIN_BACKUP_KIND $*" >> {tmp_path}/calls\necho {tmp_path}/melorin-x.mbk.age\n')
    sh.chmod(sh.stat().st_mode | stat.S_IEXEC)
    return tmp_path


async def _runs(maker):
    async with maker() as s:
        return (await s.scalars(select(BackupRun).order_by(BackupRun.created_at))).all()


async def _add(maker, **values):
    async with maker() as s:
        s.add(BackupRun(**values))
        await s.commit()


async def test_a_queued_request_is_fulfilled_in_its_own_row(maker, script):
    await _add(maker, status="queued", kind="manual", note="before the price change")
    assert await backup_main.run_queued() is True
    (run,) = await _runs(maker)
    assert (run.status, run.kind, run.file_name) == ("succeeded", "manual", "melorin-x.mbk.age") and run.finished_at
    assert (script / "calls").read_text() == "manual --note before the price change\n"
    assert await backup_main.run_queued() is False


async def test_a_scheduled_run_happens_once_per_slot_and_uses_the_panel_retention(maker, script):
    async with maker() as s:
        await backup_policy.save(s, BackupPolicy(times=("00:00",), retention_days=9, keep_min=2))
        await s.commit()
    now = dt.datetime.now(UTC) + dt.timedelta(days=2)
    assert await backup_main.run_scheduled(now) is True
    assert [r.kind for r in await _runs(maker)] == ["scheduled"]
    assert '"retention_days": 9' in (script / "backups" / ".policy.json").read_text()
    assert await backup_main.run_scheduled(dt.datetime.now(UTC)) is False


async def test_manual_runs_do_not_count_as_the_scheduled_one(maker, script):
    await _add(maker, status="succeeded", kind="manual")
    assert await backup_main.run_scheduled(dt.datetime.now(UTC)) is True


async def test_recovery_closes_interrupted_and_expired_rows(maker, script):
    now = dt.datetime.now(UTC)
    await _add(maker, status="running", kind="scheduled", created_at=now - dt.timedelta(hours=3))
    await _add(maker, status="queued", kind="manual", created_at=now - dt.timedelta(hours=2))
    await _add(maker, status="queued", kind="manual", created_at=now)
    await backup_main.recover(now)
    assert [r.status for r in await _runs(maker)] == ["failed", "failed", "queued"]
