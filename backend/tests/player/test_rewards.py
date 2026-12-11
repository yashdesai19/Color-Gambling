"""Daily bonus, sign-in, luck draw, red envelopes, gift codes: every coin move once, never twice."""

import asyncio
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import update

from app.core.db import get_sessionmaker
from app.core.periods import ist_day
from app.models import GiftCode, SignIn, User
from app.services.ledger import reconcile
from tests.factories import PASSWORD, balance_of, register, user_id_of
from tests.player.helpers import code


async def set_user(mobile: str, **values) -> None:
    async with get_sessionmaker()() as s, s.begin():
        await s.execute(update(User).where(User.mobile == mobile).values(**values))


async def bonus_ready(mobile: str) -> None:
    await set_user(mobile, last_bonus_at=datetime.now(UTC) - timedelta(hours=25))


async def ledger_is_consistent() -> bool:
    async with get_sessionmaker()() as s:
        return (await reconcile(s)).ok


# ---------------------------------------------------------------- daily bonus

async def test_daily_bonus_once_per_24h(client):
    p = await register(client)  # registering already started the 24 h timer
    r = await client.post("/api/rewards/daily", headers=p.headers)
    assert r.status_code == 409 and code(r) == "ALREADY_CLAIMED" and r.json()["error"]["message"] == "Next bonus in ~24h"
    assert r.json()["error"]["details"]["nextAt"] > 0

    await bonus_ready(p.mobile)
    before = await balance_of(p.mobile)
    r = await client.post("/api/rewards/daily", headers=p.headers)
    assert r.status_code == 200 and r.json() == {"amount": 1000, "coins": float(before + 1000)}
    assert (await client.post("/api/rewards/daily", headers=p.headers)).status_code == 409


async def test_daily_bonus_double_tap_pays_once(client):
    p = await register(client)
    await bonus_ready(p.mobile)
    before = await balance_of(p.mobile)
    results = await asyncio.gather(*(client.post("/api/rewards/daily", headers=p.headers) for _ in range(5)))
    assert sorted(r.status_code for r in results) == [200, 409, 409, 409, 409]
    assert await balance_of(p.mobile) == before + 1000
    assert await ledger_is_consistent()


# ---------------------------------------------------------------- sign-in

async def test_sign_in_streak(client):
    p = await register(client)
    uid = await user_id_of(p.mobile)
    today = ist_day(datetime.now(UTC))
    async with get_sessionmaker()() as s, s.begin():  # signed in yesterday, on day 3 of a streak
        s.add(SignIn(user_id=uid, day=today - timedelta(days=1), streak_day=3, reward=Decimal(70)))
    before = await balance_of(p.mobile)

    r = await client.post("/api/rewards/sign-in", headers=p.headers)
    assert r.status_code == 200 and r.json() == {"amount": 80, "coins": float(before + 80), "days": 4}  # 40 + 4*10
    r = await client.post("/api/rewards/sign-in", headers=p.headers)
    assert r.status_code == 409 and code(r) == "ALREADY_CLAIMED"

    sign = (await client.get("/api/rewards", headers=p.headers)).json()["sign"]
    assert (sign["days"], sign["today"], sign["total"], sign["signedToday"]) == (4, 80, 150, True)


async def test_sign_in_restarts_after_a_gap_and_is_capped(client):
    p = await register(client)
    uid = await user_id_of(p.mobile)
    async with get_sessionmaker()() as s, s.begin():
        s.add(SignIn(user_id=uid, day=ist_day(datetime.now(UTC)) - timedelta(days=2), streak_day=30, reward=Decimal(200)))
    assert (await client.get("/api/rewards", headers=p.headers)).json()["sign"]["days"] == 0  # streak broken
    r = await client.post("/api/rewards/sign-in", headers=p.headers)
    assert r.json()["days"] == 1 and r.json()["amount"] == 50


async def test_sign_in_double_tap_pays_once(client):
    p = await register(client)
    before = await balance_of(p.mobile)
    results = await asyncio.gather(*(client.post("/api/rewards/sign-in", headers=p.headers) for _ in range(4)))
    assert sorted(r.status_code for r in results) == [200, 409, 409, 409]
    assert await balance_of(p.mobile) == before + 50


# ---------------------------------------------------------------- luck draw

async def test_one_free_draw_per_day(client):
    p = await register(client)
    state = (await client.get("/api/rewards", headers=p.headers)).json()["luckDraw"]
    assert state == {"chances": 1, "total": 0, "records": []}
    before = await balance_of(p.mobile)
    r = await client.post("/api/rewards/luck-draw/spin", headers=p.headers)
    assert r.status_code == 200
    prize = r.json()["prize"]
    assert 5 <= prize <= 500 and r.json()["coins"] == float(before + Decimal(prize))
    r = await client.post("/api/rewards/luck-draw/spin", headers=p.headers)
    assert r.status_code == 409 and r.json()["error"]["message"] == "No draws left today"
    state = (await client.get("/api/rewards", headers=p.headers)).json()["luckDraw"]
    assert state["chances"] == 0 and state["total"] == prize and state["records"][0]["prize"] == prize


async def test_parallel_spins_use_one_chance(client):
    p = await register(client)
    results = await asyncio.gather(*(client.post("/api/rewards/luck-draw/spin", headers=p.headers) for _ in range(4)))
    assert sorted(r.status_code for r in results) == [200, 409, 409, 409]
    assert await ledger_is_consistent()


# ---------------------------------------------------------------- red envelopes

async def make_envelope(client, player, amount=100, password=PASSWORD):
    return await client.post("/api/envelopes", json={"amount": amount, "password": password}, headers=player.headers)


async def test_envelope_from_one_player_to_another(client):
    a, b = await register(client), await register(client)
    a0, b0 = await balance_of(a.mobile), await balance_of(b.mobile)
    r = await make_envelope(client, a, 100)
    assert r.status_code == 201 and r.json()["status"] == "waiting" and r.json()["coins"] == float(a0 - 100)
    env = r.json()["code"]

    r = await client.post("/api/redeem", json={"code": f"  {env.lower()} "}, headers=b.headers)
    assert r.status_code == 200 and r.json() == {"kind": "envelope", "amount": 100, "coins": float(b0 + 100)}
    assert (await client.post("/api/redeem", json={"code": env}, headers=b.headers)).status_code == 409

    mine = (await client.get("/api/envelopes", headers=a.headers)).json()["items"]
    assert mine[0]["status"] == "claimed" and mine[0]["claimedBy"] == f"****{b.mobile[-4:]}"
    assert await ledger_is_consistent()


async def test_envelope_rules(client):
    a = await register(client)
    r = await make_envelope(client, a, 5)
    assert r.status_code == 400 and code(r) == "BELOW_MINIMUM"
    r = await make_envelope(client, a, 100, password="not-mine")
    assert r.status_code == 400 and code(r) == "WRONG_PASSWORD"
    r = await make_envelope(client, a, 999_999)
    assert r.status_code == 400 and code(r) == "INSUFFICIENT_BALANCE"
    assert (await client.get("/api/envelopes", headers=a.headers)).json()["total"] == 0  # nothing half-made

    env = (await make_envelope(client, a, 100)).json()["code"]
    r = await client.post("/api/redeem", json={"code": env}, headers=a.headers)
    assert r.status_code == 409 and code(r) == "OWN_ENVELOPE"
    r = await client.post("/api/redeem", json={"code": "NOPE123456"}, headers=a.headers)
    assert r.status_code == 404 and code(r) == "INVALID_CODE"


async def test_two_players_race_for_one_envelope(client):
    a = await register(client)
    others = [await register(client) for _ in range(4)]
    env = (await make_envelope(client, a, 100)).json()["code"]
    results = await asyncio.gather(*(client.post("/api/redeem", json={"code": env}, headers=o.headers) for o in others))
    assert sorted(r.status_code for r in results) == [200, 409, 409, 409]
    assert await ledger_is_consistent()


# ---------------------------------------------------------------- gift codes

async def add_gift(code_: str, **values) -> None:
    async with get_sessionmaker()() as s, s.begin():
        s.add(GiftCode(code=code_, amount=Decimal(50), **values))


async def test_gift_code_once_per_player_and_max_uses(client):
    a, b, c = await register(client), await register(client), await register(client)
    await add_gift("WELCOME50X", max_uses=2)
    a0 = await balance_of(a.mobile)
    r = await client.post("/api/redeem", json={"code": "welcome50x"}, headers=a.headers)
    assert r.status_code == 200 and r.json() == {"kind": "gift", "amount": 50, "coins": float(a0 + 50)}
    r = await client.post("/api/redeem", json={"code": "WELCOME50X"}, headers=a.headers)
    assert r.status_code == 409 and r.json()["error"]["message"] == "You have already used this code"
    assert (await client.post("/api/redeem", json={"code": "WELCOME50X"}, headers=b.headers)).status_code == 200
    r = await client.post("/api/redeem", json={"code": "WELCOME50X"}, headers=c.headers)
    assert r.status_code == 409 and code(r) == "CODE_USED_UP"


async def test_disabled_and_expired_gift_codes(client):
    p = await register(client)
    await add_gift("OFFCODE01", active=False)
    await add_gift("OLDCODE01", expires_at=datetime.now(UTC) - timedelta(minutes=1))
    assert code(await client.post("/api/redeem", json={"code": "OFFCODE01"}, headers=p.headers)) == "CODE_DISABLED"
    assert code(await client.post("/api/redeem", json={"code": "OLDCODE01"}, headers=p.headers)) == "CODE_EXPIRED"


async def test_gift_code_race_respects_max_uses(client):
    players = [await register(client) for _ in range(5)]
    await add_gift("RACE2USES", max_uses=2)
    results = await asyncio.gather(*(client.post("/api/redeem", json={"code": "RACE2USES"}, headers=p.headers) for p in players))
    assert sorted(r.status_code for r in results) == [200, 200, 409, 409, 409]
    assert await ledger_is_consistent()
