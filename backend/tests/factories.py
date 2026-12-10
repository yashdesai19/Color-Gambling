"""Test helpers for both chats (owned by Chat 1; ask for additions in WORKSPLIT.md).

    from tests.factories import register, create_admin, admin_login, new_mobile

    player = await register(client)              # new player via the API; player.headers -> Authorization
    username, pw = await create_admin(role=AdminRole.viewer)
    admin = await admin_login(client, username, pw)
"""

import secrets
from dataclasses import dataclass

from httpx import AsyncClient

from app.core.db import get_sessionmaker
from app.core.security import hash_password
from app.models import Admin
from app.models.enums import AdminRole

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
