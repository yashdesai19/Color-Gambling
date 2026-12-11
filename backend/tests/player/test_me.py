"""GET/PATCH /api/me, POST /api/me/password, and login checks on every Step 6a endpoint."""

import asyncio

import pytest
from sqlalchemy import select

from app.core.db import get_sessionmaker
from app.models import User, Wallet
from app.schemas.common import to_ms
from tests.factories import PASSWORD, admin_login, create_admin, login, register
from tests.player.helpers import code, me

STEP_6A_ENDPOINTS = [
    ("GET", "/api/me"),
    ("PATCH", "/api/me"),
    ("POST", "/api/me/password"),
    ("GET", "/api/messages"),
    ("POST", "/api/messages/1/read"),
    ("GET", "/api/notices"),
    ("POST", "/api/notices/1/seen"),
    ("GET", "/api/complaints"),
    ("POST", "/api/complaints"),
    ("GET", "/api/invites"),
]


@pytest.mark.parametrize(("method", "path"), STEP_6A_ENDPOINTS)
async def test_endpoints_need_a_player_token(client, method, path):
    r = await client.request(method, path, json={})
    assert r.status_code == 401 and code(r) == "UNAUTHORIZED"


async def test_admin_token_is_not_a_player_token(client):
    admin = await admin_login(client, *(await create_admin()))
    r = await client.get("/api/me", headers=admin.headers)
    assert r.status_code == 401


# ---------------------------------------------------------------- profile

async def test_me_returns_the_profile(client):
    p = await register(client)
    async with get_sessionmaker()() as s:
        user = await s.scalar(select(User).where(User.mobile == p.mobile))
        wallet = await s.get(Wallet, user.id)
    # Compared with the database rather than fixed numbers: sign-up bonuses depend on Chat 1's ledger and settings.
    assert await me(client, p) == {
        "id": user.id,
        "mobile": p.mobile,
        "nickname": "",
        "inviteCode": user.invite_code,
        "coins": float(wallet.balance),
        "totalStaked": float(wallet.total_staked),
        "createdAt": to_ms(user.created_at),
        "lastLoginAt": to_ms(user.last_login_at),
        "lastBonusAt": to_ms(user.last_bonus_at) if user.last_bonus_at else None,
    }


async def test_set_nickname(client):
    p = await register(client)
    r = await client.patch("/api/me", json={"nickname": "  Lucky Star 🌟  "}, headers=p.headers)
    assert r.status_code == 200 and r.json()["nickname"] == "Lucky Star 🌟"
    assert (await me(client, p))["nickname"] == "Lucky Star 🌟"
    r = await client.patch("/api/me", json={"nickname": ""}, headers=p.headers)
    assert r.status_code == 200 and r.json()["nickname"] == ""


@pytest.mark.parametrize("nickname", ["x" * 21, "two\nlines", "evil\u202etxt.exe", "zero\u200bwidth"])
async def test_bad_nicknames_are_refused(client, nickname):
    p = await register(client)
    r = await client.patch("/api/me", json={"nickname": nickname}, headers=p.headers)
    assert r.status_code == 422 and r.json()["error"]["message"].startswith("nickname: ")
    assert (await me(client, p))["nickname"] == ""


# ---------------------------------------------------------------- password

async def change(client, player, old: str, new: str):
    return await client.post("/api/me/password", json={"oldPassword": old, "newPassword": new}, headers=player.headers)


async def test_change_password_ends_other_sessions(client):
    p = await register(client)
    other_device = await login(client, p.mobile)
    r = await change(client, p, PASSWORD, "newpass456")
    assert r.status_code == 200 and set(r.json()) == {"accessToken", "refreshToken", "expiresIn"}
    fresh = {"Authorization": f"Bearer {r.json()['accessToken']}"}
    assert (await client.get("/api/me", headers=fresh)).status_code == 200  # this device carries on
    for old in (p.headers, other_device.headers):  # every older session is over at once
        assert (await client.get("/api/me", headers=old)).status_code == 401
    r = await client.post("/api/auth/refresh", json={"refreshToken": other_device.refresh})
    assert r.status_code == 401
    r = await client.post("/api/auth/login", json={"mobile": p.mobile, "password": PASSWORD})
    assert r.status_code == 401 and code(r) == "INVALID_CREDENTIALS"
    await login(client, p.mobile, "newpass456")


async def test_wrong_current_password_is_400_and_keeps_the_session(client):
    # 401 would make the frontend log the player out, so a wrong current password must not be a 401.
    p = await register(client)
    r = await change(client, p, "not-my-password", "newpass456")
    assert r.status_code == 400 and code(r) == "WRONG_PASSWORD"
    assert (await client.get("/api/me", headers=p.headers)).status_code == 200
    await login(client, p.mobile, PASSWORD)


async def test_wrong_current_password_is_limited(client):
    p = await register(client)
    for _ in range(5):
        assert (await change(client, p, "not-my-password", "newpass456")).status_code == 400
    r = await change(client, p, PASSWORD, "newpass456")  # even the right one waits now
    assert r.status_code == 429 and code(r) == "RATE_LIMITED" and r.json()["error"]["details"]["retryAfter"] > 0
    await login(client, p.mobile, PASSWORD)


async def test_new_password_must_differ_and_be_valid(client):
    p = await register(client)
    r = await change(client, p, PASSWORD, PASSWORD)
    assert r.status_code == 400 and code(r) == "SAME_PASSWORD"
    r = await change(client, p, PASSWORD, "12345")
    assert r.status_code == 422 and "at least 6 characters" in r.json()["error"]["message"]


async def test_parallel_changes_never_lose_an_update(client):
    p = await register(client)
    results = await asyncio.gather(change(client, p, PASSWORD, "first-pass1"), change(client, p, PASSWORD, "second-pass2"))
    statuses = sorted(r.status_code for r in results)
    assert statuses[0] == 200 and statuses[1] in (400, 401, 409)  # one wins; the other sees a changed password or its session already ended
    winner = "first-pass1" if results[0].status_code == 200 else "second-pass2"
    loser = "second-pass2" if winner == "first-pass1" else "first-pass1"
    await login(client, p.mobile, winner)
    r = await client.post("/api/auth/login", json={"mobile": p.mobile, "password": loser})
    assert r.status_code == 401
