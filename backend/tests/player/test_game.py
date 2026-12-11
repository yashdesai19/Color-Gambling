"""POST/GET /api/bets, /api/rooms/{room}/round|history|trend, /api/results.

Rounds are settled by hand (the scheduler is off in tests). A real bet uses the real clock, so tests that bet wait
for the open part of the round first.
"""

import asyncio
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import delete, select

from app.core.db import get_sessionmaker
from app.core.periods import round_at
from app.models import Bet, Round
from app.services.ledger import reconcile
from app.services.rounds import ensure_round, settle_round
from tests.factories import balance_of, register
from tests.player.helpers import code

LOCK = 30


@pytest.fixture(autouse=True)
async def fresh_live_rounds(app):
    """Other tests may settle the live rounds early (clock moved forward); start each test from open ones.
    Test-database cleanup only: the app itself never deletes rounds or bets."""
    period = round_at(datetime.now(UTC)).period
    async with get_sessionmaker()() as s, s.begin():
        live = select(Round.id).where(Round.period == period)
        await s.execute(delete(Bet).where(Bet.round_id.in_(live)))
        await s.execute(delete(Round).where(Round.period == period))


async def wait_until_open() -> str:
    """Current period, after waiting out the lock window if needed (at most ~35 s)."""
    now = datetime.now(UTC)
    window = round_at(now)
    left = (window.ends_at - now).total_seconds()
    if left <= LOCK + 3:
        await asyncio.sleep(left + 0.5)
        window = round_at(datetime.now(UTC))
    return window.period


async def bet(client, player, **body):
    return await client.post("/api/bets", json={"room": "sky", "selection": "teal", "amount": 100, **body}, headers=player.headers)


async def settle(room: str, period: str) -> Round:
    async with get_sessionmaker()() as s:
        r = await s.scalar(select(Round).where(Round.room == room, Round.period == period))
    await settle_round(r.id, r.ends_at + timedelta(seconds=1))
    async with get_sessionmaker()() as s:
        return await s.get(Round, r.id)


async def finished_round(room: str, minutes_ago: int) -> Round:
    """A past round, created and settled by hand."""
    window = round_at(datetime.now(UTC) - timedelta(minutes=minutes_ago))
    async with get_sessionmaker()() as s, s.begin():
        r, _ = await ensure_round(s, room, window, LOCK)
        rid = r.id
    await settle_round(rid, window.ends_at + timedelta(seconds=1))
    async with get_sessionmaker()() as s:
        return await s.get(Round, rid)


async def test_bet_debits_and_lists_as_pending(client):
    p = await register(client)
    period = await wait_until_open()
    before = await balance_of(p.mobile)
    r = await bet(client, p, period=period, selection=7)
    assert r.status_code == 201
    body = r.json()
    assert body["coins"] == float(before - 100)
    assert {k: body["bet"][k] for k in ("room", "period", "selection", "amount", "fee", "status", "result", "payout")} == {
        "room": "sky", "period": period, "selection": 7, "amount": 100, "fee": 2, "status": "pending", "result": None, "payout": 0,
    }
    orders = (await client.get("/api/bets?status=pending", headers=p.headers)).json()
    assert orders["total"] == 1 and orders["items"][0]["id"] == body["bet"]["id"]


async def test_settled_bet_shows_result_and_payout(client):
    p = await register(client)
    period = await wait_until_open()
    await bet(client, p, room="ocean", period=period, selection="teal")  # own room: settling ends its live round
    before = await balance_of(p.mobile)
    r = await settle("ocean", period)
    order = (await client.get("/api/bets", headers=p.headers)).json()["items"][0]
    assert order["result"] == r.result and order["status"] in ("won", "lost") and order["settledAt"]
    if order["status"] == "won":
        assert Decimal(str(order["payout"])) > 0 and await balance_of(p.mobile) == before + Decimal(str(order["payout"]))
    else:
        assert order["payout"] == 0 and await balance_of(p.mobile) == before
    async with get_sessionmaker()() as s:
        assert (await reconcile(s)).ok


@pytest.mark.parametrize(
    ("change", "status", "err"),
    [
        ({"selection": "pink"}, 422, "VALIDATION_ERROR"),
        ({"selection": 10}, 422, "VALIDATION_ERROR"),
        ({"room": "moon"}, 422, "VALIDATION_ERROR"),
        ({"amount": 5}, 400, "BET_LIMIT"),
        ({"amount": 10.123}, 422, "VALIDATION_ERROR"),
        ({"amount": 999_999_999}, 400, "BET_LIMIT"),
        ({"period": "20200101001"}, 409, "BETTING_LOCKED"),
    ],
)
async def test_bad_bets_are_refused_and_cost_nothing(client, change, status, err):
    p = await register(client)
    before = await balance_of(p.mobile)
    r = await bet(client, p, **change)
    assert r.status_code == status and code(r) == err
    assert await balance_of(p.mobile) == before


async def test_cannot_bet_more_than_the_balance(client):
    p = await register(client)  # 1000 coins
    await wait_until_open()
    results = await asyncio.gather(*(bet(client, p, room="ember", amount=400) for _ in range(4)))
    assert sorted(r.status_code for r in results) == [201, 201, 400, 400]  # 2 x 400 fit, never a negative balance
    assert await balance_of(p.mobile) == Decimal(200)


async def test_current_round_keeps_its_secrets(client):
    r = await client.get("/api/rooms/nova/round")  # no test settles the live nova round
    assert r.status_code == 200
    body = r.json()
    assert body["period"] == round_at(datetime.now(UTC)).period and len(body["seedHash"]) == 64
    assert body["serverSeed"] is None and body["result"] is None
    assert (await client.get("/api/rooms/moon/round")).status_code == 422


async def test_history_trend_and_search(client):
    done = await finished_round("nova", minutes_ago=7)
    hist = (await client.get("/api/rooms/nova/history?size=5", headers={})).json()
    row = next(i for i in hist["items"] if i["period"] == done.period)
    assert row["result"] == done.result and row["serverSeed"] == done.server_seed and row["status"] == "settled"

    if done.period[:8] == round_at(datetime.now(UTC)).period[:8]:  # only today's rounds are in the trend
        trend = (await client.get("/api/rooms/nova/trend")).json()
        assert {"room": "nova", "period": done.period, "status": "settled", "result": done.result,
                "colors": row["colors"]} in trend

    found = (await client.get(f"/api/results?period={done.period}")).json()
    assert {"room": "nova", "period": done.period, "status": "settled", "result": done.result, "colors": row["colors"]} in found


async def test_search_refuses_running_and_bad_periods(client):
    now_period = round_at(datetime.now(UTC)).period
    r = await client.get(f"/api/results?period={now_period}")
    assert r.status_code == 409 and code(r) == "NOT_FINISHED"
    for bad in ("2026", "20261299001", "20261210999"):
        assert (await client.get(f"/api/results?period={bad}")).status_code == 422


async def test_orders_are_private(client):
    a, b = await register(client), await register(client)
    await wait_until_open()
    await bet(client, a)
    assert (await client.get("/api/bets", headers=b.headers)).json()["total"] == 0
    async with get_sessionmaker()() as s:
        assert await s.scalar(select(Bet.id).where(Bet.amount == 100).limit(1)) is not None
