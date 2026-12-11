"""Round engine: create, lock window, bets, settlement, idempotency, races, void/refund, dev override, verify."""

import asyncio
import itertools
import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.core.config import get_settings
from app.core.db import get_sessionmaker
from app.core.periods import IST, parse_period
from app.core.redis import get_redis
from app.models import Bet, LedgerEntry, Round
from app.models.enums import BetStatus, LedgerType, RoundStatus
from app.services import events, fairness, rounds, scheduler
from app.services.bets import place_bet
from app.services.game import Multipliers, payout_for
from app.services.ledger import InsufficientBalance, reconcile
from tests.factories import balance_of, give_coins, register, user_id_of

_days = itertools.count()


def fresh_round_start() -> datetime:
    """A round window no other test uses: noon IST on a unique future day."""
    day = datetime(2031, 1, 1, 12, 0, tzinfo=IST) + timedelta(days=next(_days))
    return day.astimezone(UTC)


async def player(client, coins: int = 1000) -> int:
    p = await register(client)
    uid = await user_id_of(p.mobile)
    have = await balance_of(uid)
    if have != coins:
        await give_coins(uid, coins - have)
    return uid


async def bet(uid, room, pick, amount, now, period=None):
    async with get_sessionmaker()() as s:
        return await place_bet(s, uid, room, pick, Decimal(amount), period, now=now)


async def round_row(room, period) -> Round:
    async with get_sessionmaker()() as s:
        return await s.scalar(select(Round).where(Round.room == room, Round.period == period))


async def bets_of(uid) -> list[Bet]:
    async with get_sessionmaker()() as s:
        return list((await s.scalars(select(Bet).where(Bet.user_id == uid).order_by(Bet.id))).all())


# ---------------------------------------------------------------- create / lock

async def test_tick_creates_rounds_for_open_rooms_only(client, boss, restore_settings):
    await client.put("/api/admin/settings", json={"rooms": {"nova": {"enabled": False}}}, headers=boss.headers)
    start = fresh_round_start()
    await scheduler.tick(start + timedelta(seconds=5))
    period = rounds.round_at(start).period
    for room in ("sky", "ember", "ocean"):
        r = await round_row(room, period)
        assert r.status is RoundStatus.open and r.seed_hash == fairness.seed_hash(r.server_seed)
        view = rounds.public_view(r)
        assert view.server_seed is None and view.result is None  # secret until the round is over
        assert r.lock_at == r.ends_at - timedelta(seconds=30)
    assert await round_row("nova", period) is None


async def test_lock_window(client):
    uid = await player(client)
    start = fresh_round_start()
    w = rounds.round_at(start)
    lock_at = w.lock_at(30)
    await bet(uid, "sky", "teal", 10, lock_at - timedelta(milliseconds=1))  # last moment: fine
    with pytest.raises(Exception) as err:
        await bet(uid, "sky", "teal", 10, lock_at)
    assert err.value.error_code == "BETTING_LOCKED"
    await scheduler.tick(lock_at + timedelta(seconds=1))
    assert (await round_row("sky", w.period)).status is RoundStatus.locked
    with pytest.raises(Exception) as err:  # an old period from a slow client
        await bet(uid, "sky", "teal", 10, w.ends_at + timedelta(seconds=1), period=w.period)
    assert err.value.error_code == "BETTING_LOCKED"
    assert await balance_of(uid) == 990


@pytest.mark.parametrize(
    ("patch", "pick", "amount", "code"),
    [({}, "teal", 5, "BET_LIMIT"), ({}, "teal", 100001, "BET_LIMIT"), ({}, "pink", 10, "INVALID_SELECTION"),
     ({"maintenance": True}, "teal", 10, "MAINTENANCE"), ({"rooms": {"sky": {"enabled": False}}}, "teal", 10, "ROOM_CLOSED")],
)
async def test_bet_rules(client, boss, restore_settings, patch, pick, amount, code):
    if patch:
        await client.put("/api/admin/settings", json=patch, headers=boss.headers)
    uid = await player(client)
    with pytest.raises(Exception) as err:
        await bet(uid, "sky", pick, amount, fresh_round_start())
    assert err.value.error_code == code
    assert await bets_of(uid) == [] and await balance_of(uid) == 1000


async def test_not_enough_coins_saves_nothing(client):
    uid = await player(client, 50)
    with pytest.raises(InsufficientBalance):
        await bet(uid, "sky", 3, 60, fresh_round_start())
    assert await bets_of(uid) == []


async def test_concurrent_bets_never_overspend(client):
    uid = await player(client, 1000)
    now = fresh_round_start()

    async def one():
        try:
            await bet(uid, "ember", "amber", 100, now)
        except InsufficientBalance:
            return False
        return True

    assert (await asyncio.gather(*(one() for _ in range(25)))).count(True) == 10
    assert await balance_of(uid) == 0


# ---------------------------------------------------------------- settlement

async def test_settlement_pays_every_pick_correctly(client):
    start = fresh_round_start()
    w = rounds.round_at(start)
    picks = ["teal", "amber", "indigo", *range(10)]
    uids = [await player(client, 1000) for _ in picks]
    for uid, pick in zip(uids, picks, strict=True):
        await bet(uid, "ocean", pick, 100, start)
    done = await rounds.settle_due(w.ends_at)
    s = next(x for x in done if (x.room, x.period) == ("ocean", w.period))
    r = await round_row("ocean", w.period)
    assert r.status is RoundStatus.settled and r.result == fairness.result_for(r.server_seed, "ocean", w.period)
    mult = Multipliers(Decimal(2), Decimal("1.5"), Decimal("4.5"), Decimal(9))
    for uid, pick in zip(uids, picks, strict=True):
        (b,) = await bets_of(uid)
        expected = payout_for(str(pick), Decimal(100), r.result, Decimal("0.02"), mult)
        assert (b.payout, b.status) == (expected, BetStatus.won if expected else BetStatus.lost)
        assert await balance_of(uid) == 900 + expected
    all_bets = [b for u in uids for b in await bets_of(u)]
    assert s.bets == 13 and s.paid == sum(b.payout for b in all_bets)


async def test_settling_twice_or_at_once_pays_once(client):
    uid = await player(client)
    start = fresh_round_start()
    w = rounds.round_at(start)
    for pick in range(10):  # one of these always wins
        await bet(uid, "nova", pick, 10, start)
    r = await round_row("nova", w.period)
    results = await asyncio.gather(*(rounds.settle_round(r.id, w.ends_at) for _ in range(4)))
    assert sum(x is not None for x in results) == 1
    assert await rounds.settle_round(r.id, w.ends_at + timedelta(minutes=5)) is None
    async with get_sessionmaker()() as s:
        payouts = (await s.scalars(select(LedgerEntry).where(
            LedgerEntry.user_id == uid, LedgerEntry.type == LedgerType.payout))).all()
    assert len(payouts) == 1


async def test_round_is_not_settled_before_it_ends(client):
    uid = await player(client)
    start = fresh_round_start()
    await bet(uid, "sky", 1, 10, start)
    w = rounds.round_at(start)
    assert await rounds.settle_round((await round_row("sky", w.period)).id, w.ends_at - timedelta(seconds=1)) is None


async def test_settlement_uses_the_rules_at_bet_time(client, boss, restore_settings):
    uid = await player(client)
    start = fresh_round_start()
    w = rounds.round_at(start)
    r_id = None
    for pick in range(10):
        b = await bet(uid, "ember", pick, 10, start)
        r_id = b.round_id
    await client.put("/api/admin/settings", json={"multNumber": 1, "fee": 0.5}, headers=boss.headers)
    await rounds.settle_round(r_id, w.ends_at)
    won = [b for b in await bets_of(uid) if b.status is BetStatus.won]
    assert [b.payout for b in won] == [Decimal("88.20")]  # 10 x 0.98 x 9, not the new rules


async def test_catch_up_after_downtime(client):
    uid = await player(client)
    starts = [fresh_round_start() for _ in range(3)]
    for st in starts:
        await bet(uid, "sky", "indigo", 10, st)
    await scheduler.tick(starts[-1] + timedelta(days=2))  # scheduler was "down" for days
    assert {b.status for b in await bets_of(uid)} <= {BetStatus.won, BetStatus.lost}
    async with get_sessionmaker()() as s:
        assert (await reconcile(s)).ok


async def test_events_reveal_the_seed_and_tell_the_player(client):
    uid = await player(client)
    start = fresh_round_start()
    w = rounds.round_at(start)
    b = await bet(uid, "ocean", 7, 10, start)
    redis = get_redis()
    ps = redis.pubsub()
    await ps.subscribe(events.room_channel("ocean"), events.user_channel(uid))
    for _ in range(2):
        await ps.get_message(timeout=1)
    try:
        await rounds.settle_round(b.round_id, w.ends_at)
        await events.drain()
        got = {}
        for _ in range(4):
            m = await ps.get_message(ignore_subscribe_messages=True, timeout=2)
            if m:
                data = json.loads(m["data"])
                got[data["type"]] = data
    finally:
        await ps.aclose()
    assert got["result"]["serverSeed"] and fairness.seed_hash(got["result"]["serverSeed"]) == got["result"]["seedHash"]
    assert got["bet_settled"]["betId"] == b.id
    if got["bet_settled"]["status"] == "won":  # a balance event comes only with a payout
        assert got["balance"]["reason"] == "payout"


# ---------------------------------------------------------------- void / refund

async def test_void_refunds_all_pending(client):
    a, b_ = await player(client), await player(client)
    start = fresh_round_start()
    x = await bet(a, "nova", "teal", 100, start)
    await bet(b_, "nova", 5, 50, start)
    assert await rounds.void_round(x.round_id) == 2
    assert await balance_of(a) == 1000 and await balance_of(b_) == 1000
    assert (await round_row("nova", x.period)).status is RoundStatus.void
    with pytest.raises(Exception) as err:
        await rounds.void_round(x.round_id)
    assert err.value.error_code == "CONFLICT"


async def test_refund_and_settle_race_has_one_winner(client):
    uid = await player(client)
    start = fresh_round_start()
    b = await bet(uid, "sky", "amber", 100, start)
    w = rounds.round_at(start)
    out = await asyncio.gather(rounds.refund_bet(b.id), rounds.settle_round(b.round_id, w.ends_at),
                               return_exceptions=True)
    (final,) = await bets_of(uid)
    if final.status is BetStatus.void:
        assert await balance_of(uid) == 1000
    else:
        assert isinstance(out[0], Exception) and await balance_of(uid) == 900 + final.payout
    async with get_sessionmaker()() as s:
        assert (await reconcile(s)).ok


# ---------------------------------------------------------------- dev override

async def test_override_only_in_dev(client, monkeypatch):
    uid = await player(client)
    start = fresh_round_start()
    w = rounds.round_at(start)
    with pytest.raises(Exception) as err:  # ENV=test: refused
        await rounds.set_dev_override("sky", w.period, 3)
    assert err.value.error_code == "DEV_ONLY"

    monkeypatch.setattr(get_settings(), "ENV", "dev")
    natural = None
    await rounds.set_dev_override("sky", w.period, 3)
    b = await bet(uid, "sky", 3, 10, start)
    r = await round_row("sky", w.period)
    natural = fairness.result_for(r.server_seed, "sky", w.period)

    monkeypatch.setattr(get_settings(), "ENV", "prod")  # override row exists, but production ignores it
    await rounds.settle_round(b.round_id, w.ends_at)
    r = await round_row("sky", w.period)
    assert (r.result, r.forced) == (natural, False)

    monkeypatch.setattr(get_settings(), "ENV", "dev")
    start2 = fresh_round_start()
    w2 = rounds.round_at(start2)
    await rounds.set_dev_override("ember", w2.period, 8)
    b2 = await bet(uid, "ember", 8, 10, start2)
    await rounds.settle_round(b2.round_id, w2.ends_at)
    r2 = await round_row("ember", w2.period)
    assert (r2.result, r2.forced) == (8, True)


# ---------------------------------------------------------------- verify endpoint

async def test_verify_endpoint(client):
    uid = await player(client)
    start = fresh_round_start()
    w = rounds.round_at(start)
    b = await bet(uid, "ocean", "indigo", 10, start)
    r = await client.get("/api/rounds/verify", params={"room": "ocean", "period": w.period})
    assert r.status_code == 409 and r.json()["error"]["code"] == "NOT_REVEALED"
    await rounds.settle_round(b.round_id, w.ends_at)
    body = (await client.get("/api/rounds/verify", params={"room": "ocean", "period": w.period})).json()
    assert body["hashMatches"] and body["resultMatches"] and body["result"] == body["computedResult"]
    assert (await client.get("/api/rounds/verify", params={"room": "sky", "period": "20990101001"})).status_code == 404


async def test_scheduler_has_one_leader(app):
    await get_redis().delete(scheduler.LEASE_KEY)
    a, b = scheduler.Scheduler(), scheduler.Scheduler()
    assert await a.try_lead() and not await b.try_lead()
    await a.stop()
    assert await b.try_lead()
    await b.stop()


def test_period_helper_sanity():
    assert parse_period(rounds.round_at(fresh_round_start()).period).index == 241
