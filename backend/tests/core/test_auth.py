"""Player auth: register, OTP, login, tokens, refresh rotation, logout, password reset, disabled accounts."""

import asyncio
import re
from datetime import timedelta

import pytest
from sqlalchemy import func, select, update

from app.core.db import get_sessionmaker
from app.core.security import create_token
from app.models import User, UserLogin, Wallet
from app.services.auth import INVITE_ALPHABET
from tests.factories import PASSWORD, admin_login, create_admin, login, new_mobile, register


def code(r) -> str:
    return r.json()["error"]["code"]


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def get_user(mobile: str) -> User | None:
    async with get_sessionmaker()() as s:
        return await s.scalar(select(User).where(User.mobile == mobile))


async def set_user(mobile: str, **values) -> None:
    async with get_sessionmaker()() as s, s.begin():
        await s.execute(update(User).where(User.mobile == mobile).values(**values))


async def login_count(user_id: int) -> int:
    async with get_sessionmaker()() as s:
        return await s.scalar(select(func.count()).select_from(UserLogin).where(UserLogin.user_id == user_id))


# ---------------------------------------------------------------- register

async def test_register_creates_user_wallet_and_session(client):
    p = await register(client)
    r = await client.get("/__test__/whoami", headers=p.headers)
    assert r.status_code == 200 and r.json()["mobile"] == p.mobile
    user = await get_user(p.mobile)
    assert re.fullmatch(f"[{INVITE_ALPHABET}]{{6}}", user.invite_code)
    assert user.password_hash.startswith("$2")
    async with get_sessionmaker()() as s:
        wallet = await s.get(Wallet, user.id)
    assert wallet.balance == 1000  # register bonus = dailyBonus setting
    assert user.last_bonus_at is not None  # the register bonus counts as the first daily bonus (as in the mock)
    assert await login_count(user.id) == 1


async def test_register_same_mobile_twice(client):
    p = await register(client)
    r = await client.post("/api/auth/register", json={"mobile": p.mobile, "password": PASSWORD, "otp": "1234"})
    assert r.status_code == 409 and code(r) == "ALREADY_REGISTERED"


async def test_register_same_mobile_at_the_same_time(client):
    body = {"mobile": new_mobile(), "password": PASSWORD, "otp": "1234"}
    results = await asyncio.gather(*(client.post("/api/auth/register", json=body) for _ in range(5)))
    assert sorted(r.status_code for r in results) == [201, 409, 409, 409, 409]


@pytest.mark.parametrize("otp", ["12", "1234567", "abcd", ""])
async def test_register_rejects_bad_otp(client, otp):
    r = await client.post("/api/auth/register", json={"mobile": new_mobile(), "password": PASSWORD, "otp": otp})
    assert r.status_code == 400 and code(r) == "INVALID_OTP"


async def test_register_validation_messages(client):
    r = await client.post("/api/auth/register", json={"mobile": "12345", "password": PASSWORD, "otp": "1234"})
    assert r.status_code == 422 and r.json()["error"]["message"] == "mobile: Enter a 10-digit mobile number"
    r = await client.post("/api/auth/register", json={"mobile": new_mobile(), "password": "12345", "otp": "1234"})
    assert r.status_code == 422 and "at least 6 characters" in r.json()["error"]["message"]
    r = await client.post("/api/auth/register", json={"mobile": new_mobile(), "password": "é" * 40, "otp": "1234"})
    assert r.status_code == 422 and "too long" in r.json()["error"]["message"]


async def test_register_with_invite_code(client):
    inviter = await register(client)
    invite = (await get_user(inviter.mobile)).invite_code
    invitee = await register(client, invite_code=f" {invite.lower()} ")
    assert (await get_user(invitee.mobile)).invited_by_id == (await get_user(inviter.mobile)).id


async def test_register_with_unknown_invite_code(client):
    mobile = new_mobile()
    body = {"mobile": mobile, "password": PASSWORD, "otp": "1234", "inviteCode": "000000"}  # 0 is never used
    r = await client.post("/api/auth/register", json=body)
    assert r.status_code == 400 and code(r) == "INVALID_INVITE_CODE"
    assert await get_user(mobile) is None


# ---------------------------------------------------------------- OTP

async def test_otp_send_rules(client):
    async def send(mobile: str, purpose: str):
        return await client.post("/api/auth/otp/send", json={"mobile": mobile, "purpose": purpose})

    mobile = new_mobile()
    assert (await send(mobile, "register")).status_code == 204
    again = await send(mobile, "register")
    assert again.status_code == 429 and again.json()["error"]["details"]["retryAfter"] > 0
    assert code(await send(mobile, "forgot")) == "NOT_REGISTERED"
    p = await register(client)
    assert code(await send(p.mobile, "register")) == "ALREADY_REGISTERED"
    assert (await send(p.mobile, "forgot")).status_code == 204


# ---------------------------------------------------------------- login

async def test_login_records_each_login(client):
    p = await register(client)
    again = await login(client, p.mobile)
    assert (await client.get("/__test__/whoami", headers=again.headers)).status_code == 200
    assert await login_count((await get_user(p.mobile)).id) == 2


async def test_login_errors_do_not_reveal_which_part_is_wrong(client):
    p = await register(client)
    wrong_password = await client.post("/api/auth/login", json={"mobile": p.mobile, "password": "nope-nope"})
    unknown_mobile = await client.post("/api/auth/login", json={"mobile": new_mobile(), "password": PASSWORD})
    assert wrong_password.status_code == unknown_mobile.status_code == 401
    assert wrong_password.json() == unknown_mobile.json()
    assert code(wrong_password) == "INVALID_CREDENTIALS"


async def test_login_locked_after_10_failures(client):
    p = await register(client)
    for _ in range(10):
        r = await client.post("/api/auth/login", json={"mobile": p.mobile, "password": "nope-nope"})
        assert r.status_code == 401
    r = await client.post("/api/auth/login", json={"mobile": p.mobile, "password": PASSWORD})
    assert r.status_code == 429 and code(r) == "RATE_LIMITED"


async def test_disabled_player_is_locked_out_at_once(client):
    p = await register(client)
    await set_user(p.mobile, disabled=True)
    r = await client.get("/__test__/whoami", headers=p.headers)
    assert r.status_code == 403 and code(r) == "ACCOUNT_DISABLED"
    r = await client.post("/api/auth/login", json={"mobile": p.mobile, "password": PASSWORD})
    assert r.status_code == 403 and code(r) == "ACCOUNT_DISABLED"
    assert (await client.post("/api/auth/refresh", json={"refreshToken": p.refresh})).status_code == 403


# ---------------------------------------------------------------- tokens

async def test_missing_bad_and_expired_tokens(client):
    assert code(await client.get("/__test__/whoami")) == "UNAUTHORIZED"
    assert code(await client.get("/__test__/whoami", headers=bearer("nonsense"))) == "UNAUTHORIZED"
    p = await register(client)
    user = await get_user(p.mobile)
    expired, _ = create_token(sub=user.id, aud="player", typ="access", tv=user.token_version, ttl=timedelta(seconds=-1))
    r = await client.get("/__test__/whoami", headers=bearer(expired))
    assert r.status_code == 401 and code(r) == "TOKEN_EXPIRED"
    r = await client.get("/__test__/whoami", headers=bearer(p.refresh))  # a refresh token is not an access token
    assert r.status_code == 401 and code(r) == "UNAUTHORIZED"


async def test_player_and_admin_tokens_are_not_interchangeable(client):
    p = await register(client)
    username, password = await create_admin()
    a = await admin_login(client, username, password)
    assert (await client.get("/__test__/whoami", headers=a.headers)).status_code == 401
    assert (await client.get("/__test__/admin-whoami", headers=p.headers)).status_code == 401
    assert (await client.get("/api/admin/me", headers=p.headers)).status_code == 401
    assert (await client.post("/api/auth/refresh", json={"refreshToken": a.refresh})).status_code == 401


async def test_force_logout_by_token_version(client):
    p = await register(client)
    await set_user(p.mobile, token_version=User.token_version + 1)
    assert (await client.get("/__test__/whoami", headers=p.headers)).status_code == 401
    assert (await client.post("/api/auth/refresh", json={"refreshToken": p.refresh})).status_code == 401


async def test_refresh_rotates_and_reuse_ends_every_session(client):
    p = await register(client)
    other_device = await login(client, p.mobile)
    r = await client.post("/api/auth/refresh", json={"refreshToken": p.refresh})
    assert r.status_code == 200
    new = r.json()
    assert new["refreshToken"] != p.refresh and new["expiresIn"] == 900
    assert (await client.get("/__test__/whoami", headers=bearer(new["accessToken"]))).status_code == 200

    # The used refresh token comes back: it may have been copied, so every session of the account ends.
    assert (await client.post("/api/auth/refresh", json={"refreshToken": p.refresh})).status_code == 401
    for refresh in (new["refreshToken"], other_device.refresh):
        assert (await client.post("/api/auth/refresh", json={"refreshToken": refresh})).status_code == 401
    for access in (new["accessToken"], other_device.access):
        assert (await client.get("/__test__/whoami", headers=bearer(access))).status_code == 401
    await login(client, p.mobile)  # logging in again works


async def test_logout_ends_only_this_session(client):
    p = await register(client)
    other_device = await login(client, p.mobile)
    assert (await client.post("/api/auth/logout", json={"refreshToken": p.refresh})).status_code == 204
    assert (await client.post("/api/auth/refresh", json={"refreshToken": p.refresh})).status_code == 401
    assert (await client.post("/api/auth/refresh", json={"refreshToken": other_device.refresh})).status_code == 200
    assert (await client.post("/api/auth/logout", json={"refreshToken": "junk"})).status_code == 204


# ---------------------------------------------------------------- forgot password

async def test_forgot_password_resets_and_ends_sessions(client):
    p = await register(client)
    body = {"mobile": p.mobile, "otp": "5678", "newPassword": "brand-new-pw"}
    assert (await client.post("/api/auth/forgot", json=body)).status_code == 204
    assert (await client.get("/__test__/whoami", headers=p.headers)).status_code == 401
    assert (await client.post("/api/auth/refresh", json={"refreshToken": p.refresh})).status_code == 401
    assert (await client.post("/api/auth/login", json={"mobile": p.mobile, "password": PASSWORD})).status_code == 401
    await login(client, p.mobile, "brand-new-pw")


async def test_forgot_password_unknown_mobile(client):
    body = {"mobile": new_mobile(), "otp": "5678", "newPassword": "brand-new-pw"}
    r = await client.post("/api/auth/forgot", json=body)
    assert r.status_code == 404 and code(r) == "NOT_REGISTERED"
