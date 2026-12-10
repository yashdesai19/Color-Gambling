import pytest
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError, IntegrityError

from app.core.db import get_sessionmaker
from tests.conftest import TEST_DB, alembic, ensure_database

EXPECTED_TABLES = {
    "users", "wallets", "ledger", "user_logins", "refresh_tokens", "sign_ins", "luck_draws", "rounds", "bets",
    "dev_overrides", "envelopes", "gift_codes", "gift_redemptions", "complaints", "messages", "message_recipients",
    "message_reads", "notices", "notice_seen", "settings", "content", "admins", "audit_log",
}


async def test_all_tables_exist(app):
    async with get_sessionmaker()() as s:
        rows = await s.execute(text("SELECT tablename FROM pg_tables WHERE schemaname='public'"))
        tables = {r[0] for r in rows}
    assert EXPECTED_TABLES <= tables


async def _user_with_wallet(s, mobile: str) -> int:
    uid = (await s.execute(text(
        "INSERT INTO users (mobile, password_hash, invite_code) VALUES (:m, 'x', :c) RETURNING id"
    ), {"m": mobile, "c": mobile[-6:]})).scalar_one()
    await s.execute(text("INSERT INTO wallets (user_id, balance) VALUES (:u, 100)"), {"u": uid})
    return uid


async def test_wallet_balance_cannot_go_negative(app):
    async with get_sessionmaker()() as s, s.begin():
        uid = await _user_with_wallet(s, "9000000001")
        with pytest.raises(IntegrityError):
            async with s.begin_nested():
                await s.execute(text("UPDATE wallets SET balance = -1 WHERE user_id = :u"), {"u": uid})
        await s.rollback()


async def test_ledger_is_append_only(app):
    async with get_sessionmaker()() as s, s.begin():
        uid = await _user_with_wallet(s, "9000000002")
        await s.execute(text(
            "INSERT INTO ledger (user_id, type, delta, balance_after) VALUES (:u, 'admin_adjust', 100, 100)"
        ), {"u": uid})
        for stmt in ("UPDATE ledger SET delta = 999 WHERE user_id = :u", "DELETE FROM ledger WHERE user_id = :u"):
            with pytest.raises(DBAPIError, match="append-only"):
                async with s.begin_nested():
                    await s.execute(text(stmt), {"u": uid})
        await s.rollback()


def test_migration_downgrade_and_upgrade_roundtrip():
    # Uses a scratch database so the shared test database is never dropped mid-run.
    url = make_url(TEST_DB)
    scratch = url.set(database=f"{url.database}_mig").render_as_string(hide_password=False)
    ensure_database(scratch)
    for step in (("upgrade", "head"), ("downgrade", "base"), ("upgrade", "head")):
        result = alembic(*step, db_url=scratch)
        assert result.returncode == 0, result.stderr
