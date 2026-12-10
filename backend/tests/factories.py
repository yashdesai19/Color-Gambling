"""Test helpers for both chats (owned by Chat 1; ask for additions in WORKSPLIT.md).

    from tests.factories import register, create_admin, admin_login, new_mobile

    player = await register(client)              # new player via the API; player.headers -> Authorization
    username, pw = await create_admin(role=AdminRole.viewer)
    admin = await admin_login(client, username, pw)
    await give_coins(player.mobile, 5000)       # through the real ledger (admin_adjust)
    await balance_of(player.mobile)             # Decimal
"""

import secrets
from dataclasses import dataclass
from decimal import Decimal

from httpx import AsyncClient
from sqlalchemy import select

from app.core.db import get_sessionmaker
from app.core.security import hash_password
from app.models import Admin, User, Wallet
from app.models.enums import AdminRole, LedgerType
from app.services.ledger import move_coins

PASSWORD = "secret123"


def new_mobile() -> str:
    return "9" + "".join(secrets.choice("0123456789") for _ in range(9))


@dataclass
class Login:
    access: str
    refresh: str
    mobile: str = ""
    username: str = ""
    password: str = PASSWORD

    @property
    def headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.access}"}


async def register(
    client: AsyncClient, *, mobile: str | None = None, password: str = PASSWORD, invite_code: str | None = None
) -> Login:
    mobile = mobile or new_mobile()
    body = {"mobile": mobile, "password": password, "otp": "1234"}
    if invite_code is not None:
        body["inviteCode"] = invite_code
    r = await client.post("/api/auth/register", json=body)
    assert r.status_code == 201, r.text
    return Login(r.json()["accessToken"], r.json()["refreshToken"], mobile=mobile, password=password)


async def login(client: AsyncClient, mobile: str, password: str = PASSWORD) -> Login:
    r = await client.post("/api/auth/login", json={"mobile": mobile, "password": password})
    assert r.status_code == 200, r.text
    return Login(r.json()["accessToken"], r.json()["refreshToken"], mobile=mobile, password=password)


async def create_admin(
    *, role: AdminRole = AdminRole.support, username: str | None = None, password: str = PASSWORD, active: bool = True
) -> tuple[str, str]:
    username = username or f"t_{secrets.token_hex(4)}"
    async with get_sessionmaker()() as session, session.begin():
        session.add(Admin(username=username, password_hash=await hash_password(password), role=role, active=active))
    return username, password


async def admin_login(client: AsyncClient, username: str, password: str = PASSWORD) -> Login:
    r = await client.post("/api/admin/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return Login(r.json()["accessToken"], r.json()["refreshToken"], username=username, password=password)


async def user_id_of(mobile: str) -> int:
    async with get_sessionmaker()() as session:
        user_id = await session.scalar(select(User.id).where(User.mobile == mobile))
    assert user_id is not None, f"no user {mobile}"
    return user_id


async def give_coins(who: str | int, amount: Decimal | int, *, reason: str = "test top-up") -> Decimal:
    """Credit (or, with a negative amount, debit) a player through the real ledger. `who` = mobile or user id."""
    user_id = who if isinstance(who, int) else await user_id_of(who)
    async with get_sessionmaker()() as session, session.begin():
        return await move_coins(session, user_id, Decimal(amount), LedgerType.admin_adjust, ref=reason)


async def balance_of(who: str | int) -> Decimal:
    user_id = who if isinstance(who, int) else await user_id_of(who)
    async with get_sessionmaker()() as session:
        return await session.scalar(select(Wallet.balance).where(Wallet.user_id == user_id))
