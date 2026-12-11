"""Step 10 seams: an admin acts through Chat 1's API, the player sees it through Chat 2's API and WebSocket."""

import asyncio
from datetime import UTC, datetime

import pytest
from sqlalchemy import delete, select

from app.core.db import get_sessionmaker
from app.core.periods import round_at
from app.models import Bet, Message, Notice, Round
from app.models.enums import AdminRole
from app.services.ledger import reconcile
from tests.factories import admin_login, balance_of, create_admin, register, user_id_of
from tests.player.helpers import code
from tests.player.test_game import wait_until_open
from tests.player.wsclient import connect


@pytest.fixture
async def admin(client):
    return await admin_login(client, *(await create_admin(role=AdminRole.super)))


@pytest.fixture(autouse=True)
async def clean_shared_rows(app):
    """Broadcasts and the live round are shared by every test: start each one clean (test database only)."""
    period = round_at(datetime.now(UTC)).period
    async with get_sessionmaker()() as s, s.begin():
        await s.execute(delete(Message))
        await s.execute(delete(Notice))
        live = select(Round.id).where(Round.period == period)
        await s.execute(delete(Bet).where(Bet.round_id.in_(live)))
        await s.execute(delete(Round).where(Round.period == period))


async def settle() -> None:
    await asyncio.sleep(0.3)


async def test_targeted_message_reaches_inbox_and_socket(app, client, admin):
    p, other = await register(client), await register(client)
    async with connect(app, f"/ws/sky?token={p.access}") as ws:
        await settle()
        r = await client.post("/api/admin/messages", json={"to": [p.mobile], "title": "Hi", "body": "Hello"}, headers=admin.headers)
        assert r.status_code in (200, 201), r.text
        assert (await ws.receive_type("message_new"))["title"] == "Hi"
    box = (await client.get("/api/messages", headers=p.headers)).json()
    assert box["unread"] == 1 and box["items"][0]["title"] == "Hi"
    assert (await client.get("/api/messages", headers=other.headers)).json()["total"] == 0


async def test_popup_notice_reaches_every_player(app, client, admin):
    p = await register(client)
    async with connect(app, "/ws/sky") as ws:
        await settle()
        r = await client.post("/api/admin/notices", json={"type": "popup", "title": "Maintenance", "body": "Soon"}, headers=admin.headers)
        assert r.status_code in (200, 201), r.text
        await ws.receive_type("notice_new")
    notices = (await client.get("/api/notices", headers=p.headers)).json()
    assert [(n["type"], n["title"], n["seen"]) for n in notices] == [("popup", "Maintenance", False)]


async def test_complaint_reply_is_visible_to_the_player(client, admin):
    p = await register(client)
    cid = (await client.post("/api/complaints", json={"type": "Other", "description": "Where are my coins?"}, headers=p.headers)).json()["id"]
    r = await client.post(f"/api/admin/complaints/{cid}/reply", json={"reply": "Fixed, sorry!"}, headers=admin.headers)
    assert r.status_code == 200, r.text
    mine = (await client.get("/api/complaints?status=completed", headers=p.headers)).json()["items"]
    assert mine[0]["reply"] == "Fixed, sorry!" and mine[0]["repliedAt"]


async def test_admin_gift_code_can_be_redeemed_once(client, admin):
    p = await register(client)
    r = await client.post("/api/admin/gift-codes", json={"code": "STEP10GIFT", "amount": 75, "maxUses": 1}, headers=admin.headers)
    assert r.status_code in (200, 201), r.text
    before = await balance_of(p.mobile)
    assert (await client.post("/api/redeem", json={"code": "step10gift"}, headers=p.headers)).json()["coins"] == float(before + 75)
    other = await register(client)
    assert code(await client.post("/api/redeem", json={"code": "STEP10GIFT"}, headers=other.headers)) == "CODE_USED_UP"


async def test_revoked_envelope_refunds_owner_and_cannot_be_claimed(client, admin):
    owner, friend = await register(client), await register(client)
    before = await balance_of(owner.mobile)
    env = (await client.post("/api/envelopes", json={"amount": 100, "password": owner.password}, headers=owner.headers)).json()["code"]
    r = await client.post(f"/api/admin/envelopes/{env}/revoke", headers=admin.headers)
    assert r.status_code == 200, r.text
    assert await balance_of(owner.mobile) == before
    r = await client.post("/api/redeem", json={"code": env}, headers=friend.headers)
    assert r.status_code == 404 and code(r) == "INVALID_CODE"
    assert (await client.get("/api/envelopes", headers=owner.headers)).json()["items"][0]["status"] == "revoked"


async def test_voided_round_refunds_the_bet(app, client, admin):
    p = await register(client)
    period = await wait_until_open()
    before = await balance_of(p.mobile)
    assert (await client.post("/api/bets", json={"room": "ocean", "selection": 3, "amount": 50}, headers=p.headers)).status_code == 201
    async with get_sessionmaker()() as s:
        round_id = await s.scalar(select(Round.id).where(Round.room == "ocean", Round.period == period))
    async with connect(app, f"/ws/ocean?token={p.access}") as ws:
        await settle()
        r = await client.post(f"/api/admin/rounds/{round_id}/void", json={}, headers=admin.headers)
        assert r.status_code == 200, r.text
        seen = []
        async with asyncio.timeout(5):
            while not {"round_void", "balance"} <= {e["type"] for e in seen}:
                seen.append(await ws.receive())
        assert any(e["type"] == "balance" and e["reason"] == "refund" for e in seen)  # either order
    order = (await client.get("/api/bets", headers=p.headers)).json()["items"][0]
    assert order["status"] == "void" and await balance_of(p.mobile) == before


async def test_admin_coins_and_disable_reach_the_player(app, client, admin):
    p = await register(client)
    uid = await user_id_of(p.mobile)
    async with connect(app, f"/ws/sky?token={p.access}") as ws:
        await settle()
        r = await client.post(f"/api/admin/users/{uid}/coins", json={"amount": 30, "reason": "goodwill"}, headers=admin.headers)
        assert r.status_code == 200, r.text
        assert (await ws.receive_type("balance"))["delta"] == 30
        assert (await client.post(f"/api/admin/users/{uid}/disable", headers=admin.headers)).status_code == 200
        await ws.receive_type("force_logout")
    r = await client.get("/api/me", headers=p.headers)
    assert r.status_code in (401, 403)  # the frontend drops the session on both
    async with get_sessionmaker()() as s:
        assert (await reconcile(s)).ok
