"""PRE-007: money invariants are enforced by PostgreSQL itself, not only by application code.

Runs only when ``TEST_PG_ADMIN_URL`` is set; builds a scratch database from the real Alembic baseline."""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import uuid
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import create_async_engine

API = Path(__file__).resolve().parents[2]
ADMIN_URL = os.environ.get("TEST_PG_ADMIN_URL")

pytestmark = [pytest.mark.integration, pytest.mark.skipif(not ADMIN_URL, reason="TEST_PG_ADMIN_URL not set")]

U = "00000000-0000-0000-0000-0000000000{:02d}"
INSERT_TX = "INSERT INTO ledger_transactions (id, created_at, kind, idempotency_key, currency, reverses_id) VALUES ('{}', now(), 'k', '{}', 'IRT', {})"
INSERT_ENTRY = "INSERT INTO ledger_entries (id, created_at, transaction_id, account, amount) VALUES ('{}', now(), '{}', 'acc', {})"


async def _admin(sql: str) -> None:
    engine = create_async_engine(ADMIN_URL, isolation_level="AUTOCOMMIT")
    async with engine.connect() as conn:
        await conn.execute(text(sql))
    await engine.dispose()


@pytest.fixture(scope="module")
def db_url():
    name = f"melorin_db_{uuid.uuid4().hex[:8]}"
    url = ADMIN_URL.rsplit("/", 1)[0] + "/" + name
    asyncio.run(_admin(f"CREATE DATABASE {name}"))
    env = {**os.environ, "MELORIN_DATABASE_URL": url, "PYTHONPATH": str(API)}
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=API, env=env, check=True, capture_output=True)
    yield url
    asyncio.run(_admin(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)"))


async def _run(url: str, *statements: str, replica: bool = False) -> str | None:
    """Execute the statements in ONE transaction; return the database error text, or None when it committed."""
    engine = create_async_engine(url)
    try:
        async with engine.begin() as conn:
            if replica:  # skip FK triggers only (CHECK constraints still apply); needs the superuser the test DB uses
                await conn.execute(text("SET session_replication_role = replica"))
            for sql in statements:
                await conn.execute(text(sql))
        return None
    except DBAPIError as exc:
        return str(exc.orig)
    finally:
        await engine.dispose()


def test_balanced_transaction_commits(db_url):
    assert (
        asyncio.run(
            _run(
                db_url,
                INSERT_TX.format(U.format(1), "ok-1", "NULL"),
                INSERT_ENTRY.format(U.format(2), U.format(1), 500),
                INSERT_ENTRY.format(U.format(3), U.format(1), -500),
            )
        )
        is None
    )


def test_unbalanced_transaction_is_rejected_at_commit(db_url):
    err = asyncio.run(_run(db_url, INSERT_TX.format(U.format(11), "bad-1", "NULL"), INSERT_ENTRY.format(U.format(12), U.format(11), 500)))
    assert err and "not balanced" in err
    # two lines that do not cancel are rejected as well
    err = asyncio.run(
        _run(
            db_url,
            INSERT_TX.format(U.format(13), "bad-2", "NULL"),
            INSERT_ENTRY.format(U.format(14), U.format(13), 500),
            INSERT_ENTRY.format(U.format(15), U.format(13), -400),
        )
    )
    assert err and "not balanced" in err


def test_zero_line_is_rejected(db_url):
    err = asyncio.run(_run(db_url, INSERT_TX.format(U.format(21), "zero-1", "NULL"), INSERT_ENTRY.format(U.format(22), U.format(21), 0)))
    assert err and "ck_ledger_entries_amount_nonzero" in err


def test_transaction_cannot_reverse_itself(db_url):
    err = asyncio.run(_run(db_url, INSERT_TX.format(U.format(31), "self-1", f"'{U.format(31)}'")))
    assert err and "ck_ledger_transactions_not_self_reversal" in err


PAYMENT = (
    "INSERT INTO payments (id, user_id, store_id, purpose, provider, amount, currency, status) "
    "VALUES ('{id}', '{u}', '{u}', 'wallet_topup', 'manual_card', {amount}, 'IRT', '{status}')"
)


def test_payment_amount_must_be_positive_and_status_known(db_url):
    zero = PAYMENT.format(id=U.format(41), u=U.format(40), amount=0, status="pending")
    neg = PAYMENT.format(id=U.format(42), u=U.format(40), amount=-5, status="pending")
    bad = PAYMENT.format(id=U.format(43), u=U.format(40), amount=5, status="paid")
    ok = PAYMENT.format(id=U.format(44), u=U.format(40), amount=5, status="pending")
    assert "ck_payments_amount_positive" in (asyncio.run(_run(db_url, zero, replica=True)) or "")
    assert "ck_payments_amount_positive" in (asyncio.run(_run(db_url, neg, replica=True)) or "")
    assert "ck_payments_status_valid" in (asyncio.run(_run(db_url, bad, replica=True)) or "")
    assert asyncio.run(_run(db_url, ok, replica=True)) is None


def test_wallet_status_is_restricted(db_url):
    sql = (
        "INSERT INTO wallets (id, user_id, store_id, kind, currency, balance, status) VALUES ('{}', '{}', '{}', 'customer', 'IRT', 0, '{}')"
    )
    assert "ck_wallets_status_valid" in (
        asyncio.run(_run(db_url, sql.format(U.format(51), U.format(50), U.format(50), "frozen"), replica=True)) or ""
    )
    assert asyncio.run(_run(db_url, sql.format(U.format(52), U.format(50), U.format(50), "active"), replica=True)) is None
