"""The ledger: atomic moves, no overspending under concurrency, events after commit, reconciliation, bonuses."""

import asyncio
import json
import random
import re
from decimal import Decimal
from itertools import pairwise
from pathlib import Path

import pytest
from sqlalchemy import select, text

from app.core.db import get_sessionmaker
from app.core.redis import get_redis
from app.models import LedgerEntry, Wallet
from app.models.enums import AdminRole, LedgerType
from app.services import events
from app.services.ledger import InsufficientBalance, get_balance, move_coins, reconcile
from tests.factories import admin_login, balance_of, create_admin, give_coins, register, user_id_of

APP_DIR = Path(__file__).resolve().parents[2] / "app"


async def new_player(client, coins: int = 0) -> int:
    p = await register(client)
    user_id = await user_id_of(p.mobile)
    start = await balance_of(user_id)
    if coins != start:
        await give_coins(user_id, coins - start, reason="test: set balance")
    return user_id


async def ledger_rows(user_id: int) -> list[LedgerEntry]:
    async with get_sessionmaker()() as s:
        return list((await s.scalars(select(LedgerEntry).where(LedgerEntry.user_id == user_id)
                                     .order_by(LedgerEntry.id))).all())


async def move(user_id: int, delta, kind=LedgerType.admin_adjust, ref: str = "") -> Decimal:
    async with get_sessionmaker()() as s, s.begin():
        return await move_coins(s, user_id, Decimal(delta), kind, ref=ref)


# ---------------------------------------------------------------- basic moves

async def test_credit_and_debit_write_ledger_rows(client):
    uid = await new_player(client, 0)
    assert await move(uid, 500, ref="gift") == 500
    assert await move(uid, "-120.50", LedgerType.bet, ref="sky:20261210001") == Decimal("379.50")
    rows = await ledger_rows(uid)
    last_two = [(r.type, r.delta, r.balance_after, r.ref) for r in rows[-2:]]
    assert last_two == [
        (LedgerType.admin_adjust, Decimal(500), Decimal(500), "gift"),
        (LedgerType.bet, Decimal("-120.50"), Decimal("379.50"), "sky:20261210001"),
    ]
    async with get_sessionmaker()() as s:
        assert await get_balance(s, uid) == Decimal("379.50")


async def test_overspend_changes_nothing(client):
    uid = await new_player(client, 100)
    rows_before = len(await ledger_rows(uid))
    with pytest.raises(InsufficientBalance):
        await move(uid, "-100.01", LedgerType.bet)
    assert await balance_of(uid) == 100
    assert len(await ledger_rows(uid)) == rows_before
    assert await move(uid, -100, LedgerType.bet) == 0  # exactly to zero is fine


async def test_bad_amounts_and_misuse_are_refused(client):
    uid = await new_player(client, 100)
    async with get_sessionmaker()() as s:
        async with s.begin():
            for bad, error in ((0, ValueError), (Decimal("0.001"), ValueError), (1.5, TypeError), (True, TypeError)):
                with pytest.raises(error):
                    await move_coins(s, uid, bad, LedgerType.admin_adjust)
            with pytest.raises(ValueError):
                await move_coins(s, uid, 1, LedgerType.admin_adjust, ref="x" * 201)
            with pytest.raises(ValueError):
                await move_coins(s, uid, 1, "not_a_type")
            with pytest.raises(RuntimeError):  # never inside a savepoint
                async with s.begin_nested():
                    await move_coins(s, uid, 1, LedgerType.admin_adjust)
        with pytest.raises(RuntimeError):  # never outside a transaction
            await move_coins(s, uid, 1, LedgerType.admin_adjust)
    assert await balance_of(uid) == 100


async def test_stake_total_follows_bets_and_refunds(client):
    uid = await new_player(client, 1000)
    await move(uid, -300, LedgerType.bet)
    await move(uid, -200, LedgerType.bet)
    await move(uid, 200, LedgerType.refund)
    await move(uid, 50, LedgerType.payout)  # winnings don't count as stake
    async with get_sessionmaker()() as s:
        wallet = await s.get(Wallet, uid)
    assert (wallet.balance, wallet.total_staked) == (Decimal(750), Decimal(300))


# ---------------------------------------------------------------- concurrency

async def test_fifty_concurrent_debits_never_overspend(client):
    uid = await new_player(client, 1000)

    async def debit() -> bool:
        try:
            await move(uid, -100, LedgerType.bet, ref="race")
        except InsufficientBalance:
            return False
        return True

    results = await asyncio.gather(*(debit() for _ in range(50)))
    assert results.count(True) == 10
    assert await balance_of(uid) == 0
    assert sum(1 for r in await ledger_rows(uid) if r.ref == "race") == 10
    async with get_sessionmaker()() as s:
        assert (await s.get(Wallet, uid)).total_staked == 1000


async def test_mixed_concurrent_moves_add_up(client):
    uid = await new_player(client, 200)
    rng = random.Random(7)
    deltas = [Decimal(rng.choice([-90, -45, 30, 60, -150])) for _ in range(40)]

    async def attempt(delta: Decimal) -> Decimal:
        try:
            await move(uid, delta, ref="mixed")
        except InsufficientBalance:
            return Decimal(0)
        return delta

    applied = await asyncio.gather(*(attempt(d) for d in deltas))
    assert await balance_of(uid) == 200 + sum(applied)
    rows = await ledger_rows(uid)
    for prev, row in pairwise(rows):  # every row continues the one before it
        assert row.balance_after == prev.balance_after + row.delta


# ---------------------------------------------------------------- events

async def test_balance_event_after_commit_only(client):
    uid = await new_player(client, 0)
    pubsub = get_redis().pubsub()
    await pubsub.subscribe(events.user_channel(uid))
    await pubsub.get_message(timeout=1)
    try:
        await move(uid, 75, ref="event test")
        await events.drain()
        message = await pubsub.get_message(ignore_subscribe_messages=True, timeout=2)
        assert json.loads(message["data"]) == {"type": "balance", "coins": 75.0, "delta": 75.0, "reason": "admin_adjust"}

        async with get_sessionmaker()() as s:  # rolled back: no event
            with pytest.raises(ZeroDivisionError):
                async with s.begin():
                    await move_coins(s, uid, 5, LedgerType.admin_adjust)
                    1 / 0  # noqa: B018 - force a rollback
        await events.drain()
        assert await pubsub.get_message(ignore_subscribe_messages=True, timeout=0.5) is None
    finally:
        await pubsub.aclose()
    assert await balance_of(uid) == 75


# ---------------------------------------------------------------- reconciliation

async def test_reconcile_is_clean_after_real_moves(client):
    await new_player(client, 1234)
    async with get_sessionmaker()() as s:
        result = await reconcile(s)
    assert result.ok, result
    assert result.wallet_total == result.ledger_total
    assert result.users_checked > 0


async def test_reconcile_finds_a_balance_changed_outside_the_ledger(client):
    uid = await new_player(client, 100)
    async with get_sessionmaker()() as s, s.begin():
        await s.execute(text("UPDATE wallets SET balance = balance + 5 WHERE user_id = :u"), {"u": uid})
        result = await reconcile(s)
        await s.rollback()  # never committed
    assert not result.ok
    assert [(m["userId"], m["diff"]) for m in result.mismatches] == [(uid, Decimal(5))]


async def test_reconcile_finds_a_ledger_row_that_breaks_the_chain(client):
    uid = await new_player(client, 100)
    async with get_sessionmaker()() as s, s.begin():
        await s.execute(text(
            "INSERT INTO ledger (user_id, type, delta, balance_after) VALUES (:u, 'admin_adjust', 10, 999)"
        ), {"u": uid})
        result = await reconcile(s)
        await s.rollback()  # the ledger is append-only, so this test never commits
    assert [r["userId"] for r in result.broken_rows] == [uid]
    assert result.broken_rows[0]["expected"] == 110 and result.broken_rows[0]["recorded"] == 999


# ---------------------------------------------------------------- register / invite bonuses

async def test_register_bonus_and_invite_bonus_for_both(client):
    inviter = await register(client)
    inviter_id = await user_id_of(inviter.mobile)
    async with get_sessionmaker()() as s:
        code = (await s.execute(text("SELECT invite_code FROM users WHERE id = :u"), {"u": inviter_id})).scalar_one()
    invitee = await register(client, invite_code=code)
    invitee_id = await user_id_of(invitee.mobile)

    assert await balance_of(inviter_id) == 1200
    assert await balance_of(invitee_id) == 1200
    assert [(r.type, r.delta, r.ref) for r in await ledger_rows(invitee_id)] == [
        (LedgerType.register_bonus, Decimal(1000), ""),
        (LedgerType.invite_bonus, Decimal(200), f"invited by {code}"),
    ]
    assert [(r.type, r.ref) for r in await ledger_rows(inviter_id)][-1] == (
        LedgerType.invite_bonus, f"invitee ****{invitee.mobile[-4:]}",
    )


async def test_bonuses_follow_the_settings(client, restore_settings):
    username, password = await create_admin(role=AdminRole.super)
    boss = await admin_login(client, username, password)
    r = await client.put("/api/admin/settings", json={"dailyBonus": 500, "inviteBonus": 0}, headers=boss.headers)
    assert r.status_code == 200
    inviter = await register(client)
    async with get_sessionmaker()() as s:
        code = (await s.execute(text("SELECT invite_code FROM users WHERE mobile = :m"),
                                {"m": inviter.mobile})).scalar_one()
    invitee = await register(client, invite_code=code)
    assert await balance_of(invitee.mobile) == 500  # no invite bonus when it is set to 0
    assert await balance_of(inviter.mobile) == 500


# ---------------------------------------------------------------- guard

WALLET_WRITES = re.compile(
    r"update\(\s*(Wallet|_wallets)\b|UPDATE\s+wallets|\.(balance|total_staked)\s*[-+]?=[^=]"
    r"|insert\(\s*Wallet\b|Wallet\([^)]*balance\s*=",
    re.IGNORECASE,
)


def test_only_the_ledger_writes_balances():
    """Hard rule: every coin change goes through services/ledger.py. This scans all app code (both chats)."""
    offenders = []
    for path in APP_DIR.rglob("*.py"):
        if path.name == "ledger.py" and path.parent.name == "services":
            continue
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if WALLET_WRITES.search(line) and not line.lstrip().startswith("#"):
                offenders.append(f"{path.relative_to(APP_DIR)}:{number}: {line.strip()}")
    assert offenders == [], "Balances may only change through move_coins():\n" + "\n".join(offenders)


@pytest.mark.parametrize(
    ("line", "is_write"),
    [
        ("wallet.balance += 5", True),
        ("w.balance = Decimal(0)", True),
        ("w.total_staked -= stake", True),
        ("await s.execute(update(Wallet).values(balance=0))", True),
        ('await s.execute(text("UPDATE wallets SET balance = 0"))', True),
        ("session.add(Wallet(user_id=1, balance=100))", True),
        ("coins=row.balance if row.balance is not None else Decimal(0),", False),
        ("total_staked=row.total_staked,", False),
        ("if wallet.balance >= amount:", False),
        ("assert w.balance == 10", False),
        ("session.add(Wallet(user_id=user.id))", False),
    ],
)
def test_guard_pattern(line, is_write):
    assert bool(WALLET_WRITES.search(line)) is is_write
