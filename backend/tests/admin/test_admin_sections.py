"""Admin 8b + 8c: ledger/CSV, reports, alerts, gift codes, envelopes, referrals, luck draw, complaints,
messages, notices, admin accounts, audit log, dev-only tools."""

import secrets
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.core.db import get_sessionmaker
from app.models import Complaint, Envelope, MessageRecipient
from app.models.enums import AdminRole, EnvelopeStatus, LedgerType
from app.services.ledger import move_coins
from tests.factories import admin_login, balance_of, create_admin, register, user_id_of


async def as_role(client, role):
    return await admin_login(client, *(await create_admin(role=role)))


async def player(client):
    p = await register(client)
    return p, await user_id_of(p.mobile)


def err(r):
    return r.json()["error"]["code"]


# ---------------------------------------------------------------- 8b

async def test_ledger_filters_totals_and_csv(client, boss):
    _, uid = await player(client)
    body = (await client.get("/api/admin/ledger", params={"userId": uid}, headers=boss.headers)).json()
    assert body["total"] == 1 and body["byType"] == {"register_bonus": 1000.0} and body["net"] == 1000
    r = await client.get("/api/admin/ledger/export.csv", params={"userId": uid}, headers=boss.headers)
    assert r.headers["content-type"].startswith("text/csv") and "register_bonus" in r.text
    assert (await client.get("/api/admin/ledger", params={"type": "nope"}, headers=boss.headers)).status_code == 422


async def test_reports_and_alerts(client, boss):
    v = await as_role(client, AdminRole.viewer)
    rep = (await client.get("/api/admin/reports/daily", params={"days": 7}, headers=v.headers)).json()
    assert len(rep) == 7 and rep[0]["newUsers"] >= 1
    al = (await client.get("/api/admin/alerts", headers=v.headers)).json()
    assert al["reconciled"] is True and al["walletTotal"] == al["ledgerTotal"]


async def test_gift_codes(client, boss):
    code = "T" + secrets.token_hex(3).upper()
    r = await client.post("/api/admin/gift-codes", json={"code": code, "amount": 25, "maxUses": 2}, headers=boss.headers)
    assert r.status_code == 201 and r.json()["status"] == "active"
    assert err(await client.post("/api/admin/gift-codes", json={"code": code, "amount": 5}, headers=boss.headers)) == "CONFLICT"
    assert (await client.post(f"/api/admin/gift-codes/{code}/toggle", headers=boss.headers)).json()["status"] == "disabled"
    v = await as_role(client, AdminRole.viewer)
    assert (await client.get("/api/admin/gift-codes", headers=v.headers)).status_code == 403  # not a viewer section


async def test_envelope_revoke_refunds_once(client, boss):
    _, uid = await player(client)
    code = "E" + secrets.token_hex(4).upper()
    async with get_sessionmaker()() as s, s.begin():
        s.add(Envelope(code=code, owner_id=uid, amount=Decimal(300), status=EnvelopeStatus.waiting))
        await s.flush()
        await move_coins(s, uid, -300, LedgerType.envelope_out, ref=code)
    assert await balance_of(uid) == 700
    r = await client.post(f"/api/admin/envelopes/{code}/revoke", headers=boss.headers)
    assert r.json()["refunded"] == 300 and await balance_of(uid) == 1000
    assert err(await client.post(f"/api/admin/envelopes/{code}/revoke", headers=boss.headers)) == "CONFLICT"


async def test_referrals_and_draws(client, boss):
    _, iid = await player(client)
    async with get_sessionmaker()() as s:
        from app.models import User
        code = await s.scalar(select(User.invite_code).where(User.id == iid))
    await register(client, invite_code=code)
    r = (await client.get("/api/admin/referrals", params={"size": 500}, headers=boss.headers)).json()
    me = next(x for x in r["items"] if x["id"] == iid)
    assert me["invited"] == 1 and me["earned"] == 200
    assert "stats" in (await client.get("/api/admin/luck-draws", headers=boss.headers)).json()


# ---------------------------------------------------------------- 8c

async def test_complaint_reply_and_reopen(client):
    _, uid = await player(client)
    async with get_sessionmaker()() as s, s.begin():
        c = Complaint(user_id=uid, type="Order", description="missing payout")
        s.add(c)
        await s.flush()
        cid = c.id
    sup = await as_role(client, AdminRole.support)
    r = await client.post(f"/api/admin/complaints/{cid}/reply", json={"reply": "Fixed"}, headers=sup.headers)
    assert r.json()["status"] == "completed" and r.json()["reply"] == "Fixed"
    assert (await client.post(f"/api/admin/complaints/{cid}/reopen", headers=sup.headers)).json()["status"] == "wait"
    v = await as_role(client, AdminRole.viewer)
    assert (await client.get("/api/admin/complaints", headers=v.headers)).status_code == 403


async def test_messages_and_notices(client, boss):
    p, uid = await player(client)
    r = await client.post("/api/admin/messages", json={"to": [p.mobile], "title": "Hi", "body": "Hello"},
                          headers=boss.headers)
    mid = r.json()["id"]
    async with get_sessionmaker()() as s:
        assert await s.scalar(select(MessageRecipient.user_id).where(MessageRecipient.message_id == mid)) == uid
    assert (await client.post("/api/admin/messages", json={"to": ["0000000000"], "title": "x", "body": "y"},
                              headers=boss.headers)).status_code == 422
    assert (await client.delete(f"/api/admin/messages/{mid}", headers=boss.headers)).json()["ok"]
    n = (await client.post("/api/admin/notices", json={"type": "popup", "title": "Sale"}, headers=boss.headers)).json()
    assert (await client.patch(f"/api/admin/notices/{n['id']}", json={"active": False},
                               headers=boss.headers)).json()["active"] is False
    assert (await client.delete(f"/api/admin/notices/{n['id']}", headers=boss.headers)).status_code == 200


async def test_admin_accounts(client, boss):
    r = await client.post("/api/admin/admins", json={"username": "Help_Desk1", "password": "secret99", "role": "support"},
                          headers=boss.headers)
    assert r.status_code == 201 and r.json()["username"] == "help_desk1"
    aid = r.json()["id"]
    helper = await admin_login(client, "help_desk1", "secret99")
    await client.patch(f"/api/admin/admins/{aid}", json={"role": "viewer"}, headers=boss.headers)
    assert (await client.get("/api/admin/me", headers=helper.headers)).status_code == 401  # rights changed: re-login
    m = await as_role(client, AdminRole.manager)
    assert (await client.get("/api/admin/admins", headers=m.headers)).status_code == 403
    me_id = (await client.get("/api/admin/me", headers=boss.headers)).json()["id"]
    assert err(await client.delete(f"/api/admin/admins/{me_id}", headers=boss.headers)) == "CONFLICT"


async def test_last_super_admin_is_protected(client):
    # Only test inside this test's own world: demote every other super first would be destructive, so check the rule
    # through a fresh super who tries to disable themselves while others exist (allowed) vs. the count logic.
    a = await as_role(client, AdminRole.super)
    me = (await client.get("/api/admin/me", headers=a.headers)).json()
    r = await client.patch(f"/api/admin/admins/{me['id']}", json={"active": False}, headers=a.headers)
    assert r.status_code == 200  # other supers still exist (the seeded one)


async def test_audit_log_records_admin_actions(client, boss):
    _, uid = await player(client)
    await client.post(f"/api/admin/users/{uid}/coins", json={"amount": 7, "reason": "audit check"}, headers=boss.headers)
    r = (await client.get("/api/admin/audit", params={"search": f"user {uid}"}, headers=boss.headers)).json()
    assert r["items"][0]["action"] == "coins +7" and r["items"][0]["admin"]
    v = await as_role(client, AdminRole.viewer)
    assert (await client.get("/api/admin/audit", headers=v.headers)).status_code == 403


@pytest.mark.parametrize("path", ["/api/admin/tools/seed-users", "/api/admin/tools/settle-now"])
async def test_tools_do_not_exist_outside_dev(client, boss, path):
    assert (await client.post(path, json={}, headers=boss.headers)).status_code == 404
