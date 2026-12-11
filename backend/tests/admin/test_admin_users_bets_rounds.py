"""Admin 8a: dashboard, users, bets, rounds — role checks, ledger-backed coin changes, refunds, voids."""

import itertools
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.core.db import get_sessionmaker
from app.core.periods import IST, round_at
from app.models import AuditLog, MessageRecipient
from app.models.enums import AdminRole
from app.services.bets import place_bet
from tests.factories import admin_login, balance_of, create_admin, register, user_id_of

_days = itertools.count(500)


async def as_role(client, role):
    return await admin_login(client, *(await create_admin(role=role)))


async def new_player(client):
    p = await register(client)
    return p, await user_id_of(p.mobile)


def code(r):
    return r.json()["error"]["code"]


@pytest.mark.parametrize(("role", "read", "write"), [
    (AdminRole.super, 200, 200), (AdminRole.manager, 200, 200),
    (AdminRole.support, 200, 200), (AdminRole.viewer, 200, 403),
])
async def test_users_permissions(client, role, read, write):
    a = await as_role(client, role)
    _, uid = await new_player(client)
    assert (await client.get("/api/admin/users", headers=a.headers)).status_code == read
    r = await client.post(f"/api/admin/users/{uid}/coins", json={"amount": 5, "reason": "t"}, headers=a.headers)
    assert r.status_code == write


async def test_user_list_search_paging_and_detail(client, boss):
    p, uid = await new_player(client)
    r = await client.get("/api/admin/users", params={"search": p.mobile, "size": 5}, headers=boss.headers)
    body = r.json()
    assert body["total"] == 1 and body["items"][0]["coins"] == 1000 and body["items"][0]["vip"] == 0
    assert set(body) >= {"items", "total", "page", "size"}
    assert (await client.get("/api/admin/users", params={"sort": "nope"}, headers=boss.headers)).status_code == 422
    d = (await client.get(f"/api/admin/users/{uid}", headers=boss.headers)).json()
    assert d["mobile"] == p.mobile and len(d["logins"]) == 1
    led = (await client.get(f"/api/admin/users/{uid}/ledger", headers=boss.headers)).json()
    assert led["items"][0]["type"] == "register_bonus"


async def test_coins_add_remove_through_ledger_and_audit(client, boss):
    _, uid = await new_player(client)
    r = await client.post(f"/api/admin/users/{uid}/coins", json={"amount": -400, "reason": "correction"},
                          headers=boss.headers)
    assert r.json()["coins"] == 600
    r = await client.post(f"/api/admin/users/{uid}/coins", json={"amount": -601, "reason": "too much"},
                          headers=boss.headers)
    assert r.status_code == 400 and r.json()["error"]["message"] == "Cannot go below 0"
    assert await balance_of(uid) == 600
    async with get_sessionmaker()() as s:
        actions = (await s.scalars(select(AuditLog.action).where(AuditLog.target == f"user {uid}"))).all()
    assert actions == ["coins -400"]


async def test_disable_ends_sessions_and_enable(client, boss):
    p, uid = await new_player(client)
    await client.post(f"/api/admin/users/{uid}/disable", headers=boss.headers)
    assert (await client.get("/__test__/whoami", headers=p.headers)).status_code == 401
    assert code(await client.post("/api/auth/login", json={"mobile": p.mobile, "password": p.password})) == "ACCOUNT_DISABLED"
    await client.post(f"/api/admin/users/{uid}/enable", headers=boss.headers)
    assert (await client.post("/api/auth/login", json={"mobile": p.mobile, "password": p.password})).status_code == 200


async def test_profile_reset_delete(client, boss):
    p, uid = await new_player(client)
    r = await client.patch(f"/api/admin/users/{uid}", json={"nickname": "Ace", "tags": ["vip", "vip", "test"]},
                           headers=boss.headers)
    assert r.json()["tags"] == ["vip", "test"]
    await client.post(f"/api/admin/users/{uid}/reset", headers=boss.headers)
    assert await balance_of(uid) == 0
    await client.delete(f"/api/admin/users/{uid}", headers=boss.headers)
    assert (await client.get(f"/api/admin/users/{uid}", headers=boss.headers)).status_code == 404
    assert (await client.post("/api/auth/login", json={"mobile": p.mobile, "password": p.password})).status_code == 401


async def test_bulk_coins_and_message(client, boss):
    ids = [(await new_player(client))[1] for _ in range(3)]
    r = await client.post("/api/admin/users/bulk", json={"userIds": ids, "action": "coins", "amount": 50},
                          headers=boss.headers)
    assert r.json()["affected"] == 3 and {await balance_of(i) for i in ids} == {Decimal(1050)}
    r = await client.post("/api/admin/users/bulk", json={"userIds": ids, "action": "message", "title": "Hi",
                                                         "body": "Hello"}, headers=boss.headers)
    async with get_sessionmaker()() as s:
        got = set((await s.scalars(select(MessageRecipient.user_id).where(MessageRecipient.user_id.in_(ids)))).all())
    assert got == set(ids)


def round_start():
    return (datetime(2033, 1, 1, 12, tzinfo=IST) + timedelta(days=next(_days))).astimezone(UTC)


async def test_bets_filter_totals_and_refund(client, boss):
    _, uid = await new_player(client)
    start = round_start()
    async with get_sessionmaker()() as s:
        b = await place_bet(s, uid, "sky", 4, Decimal(100), now=start)
    r = (await client.get("/api/admin/bets", params={"userId": uid, "status": "pending"}, headers=boss.headers)).json()
    assert r["total"] == 1 and r["totals"]["stake"] == 100 and r["items"][0]["selection"] == 4
    r = await client.post(f"/api/admin/bets/{b.id}/refund", headers=boss.headers)
    assert r.json()["status"] == "void" and await balance_of(uid) == 1000
    assert code(await client.post(f"/api/admin/bets/{b.id}/refund", headers=boss.headers)) == "CONFLICT"


async def test_live_rounds_exposure_and_void(client, boss):
    a = await as_role(client, AdminRole.viewer)
    live = (await client.get("/api/admin/rounds/live", headers=a.headers)).json()
    assert len(live) == 4 and all(len(x["exposure"]) == 10 for x in live)
    assert "naturalResult" not in live[0]  # secret outside dev
    _, uid = await new_player(client)
    now = datetime.now(UTC)
    w = round_at(now)
    if (w.lock_at(30) - now).total_seconds() < 2:
        pytest.skip("too close to the lock")
    async with get_sessionmaker()() as s:
        b = await place_bet(s, uid, "ocean", 7, Decimal(10), now=now)
    ocean = next(x for x in (await client.get("/api/admin/rounds/live", headers=boss.headers)).json()
                 if x["room"] == "ocean")
    assert ocean["exposure"][7] >= Decimal("88.2") and ocean["byPick"]["Number 7"] >= 10
    # Void a round far in the future: the live round is shared with other tests (and the player chat's tests).
    async with get_sessionmaker()() as s:
        future = await place_bet(s, uid, "ocean", 2, Decimal(10), now=round_start())
    assert (await client.post(f"/api/admin/rounds/{future.round_id}/void", headers=a.headers)).status_code == 403
    r = await client.post(f"/api/admin/rounds/{future.round_id}/void", headers=boss.headers)
    assert r.json()["refunded"] == 1 and await balance_of(uid) == 990  # the live bet of 10 is still pending
    hist = (await client.get("/api/admin/rounds/history", params={"room": "ocean", "size": 500},
                             headers=boss.headers)).json()
    assert any(x["id"] == future.round_id and x["status"] == "void" for x in hist["items"])
    assert b.status.value == "pending"


async def test_force_result_route_does_not_exist_outside_dev(client, boss):
    r = await client.put("/api/admin/rounds/override", json={"room": "sky", "result": 3}, headers=boss.headers)
    assert r.status_code in (404, 405)


async def test_dashboard(client):
    a = await as_role(client, AdminRole.viewer)
    d = (await client.get("/api/admin/dashboard", headers=a.headers)).json()
    assert d["users"] >= 1 and len(d["last7Days"]) == 7 and d["coinsInCirculation"] > 0
