"""Admin auth, the seeded super admin, and role permissions (same as ROLES in frontend/src/pages/Admin.jsx)."""

import re
from pathlib import Path

import pytest
from sqlalchemy import select, update

from app.api.deps import require
from app.core.config import get_settings
from app.core.db import get_sessionmaker
from app.models import Admin, AuditLog
from app.models.enums import AdminRole
from app.permissions import ROLES, Section
from tests.factories import admin_login, create_admin

ADMIN_JSX = Path(__file__).resolve().parents[3] / "frontend" / "src" / "pages" / "Admin.jsx"


def code(r) -> str:
    return r.json()["error"]["code"]


async def set_admin(username: str, **values) -> None:
    async with get_sessionmaker()() as s, s.begin():
        await s.execute(update(Admin).where(Admin.username == username).values(**values))


async def test_seeded_super_admin_and_me(client):
    settings = get_settings()
    a = await admin_login(client, settings.ADMIN_SEED_USERNAME, settings.ADMIN_SEED_PASSWORD)
    r = await client.get("/api/admin/me", headers=a.headers)
    assert r.status_code == 200
    assert r.json() == {
        "id": r.json()["id"], "username": settings.ADMIN_SEED_USERNAME, "role": "super", "roleLabel": "Super Admin",
        "sections": [s.value for s in Section], "write": True,
    }


async def test_admin_login_errors_look_the_same(client):
    username, _ = await create_admin()
    wrong_password = await client.post("/api/admin/auth/login", json={"username": username, "password": "wrong-pw"})
    unknown_user = await client.post("/api/admin/auth/login", json={"username": "nobody_here", "password": "wrong-pw"})
    assert wrong_password.status_code == unknown_user.status_code == 401
    assert wrong_password.json() == unknown_user.json()
    assert code(wrong_password) == "INVALID_CREDENTIALS"


async def test_admin_login_locked_after_5_failures(client):
    username, password = await create_admin()
    for _ in range(5):
        r = await client.post("/api/admin/auth/login", json={"username": username, "password": "wrong-pw"})
        assert r.status_code == 401
    r = await client.post("/api/admin/auth/login", json={"username": username, "password": password})
    assert r.status_code == 429 and code(r) == "RATE_LIMITED"


async def test_disabled_admin(client):
    username, password = await create_admin(active=False)
    r = await client.post("/api/admin/auth/login", json={"username": username, "password": password})
    assert r.status_code == 403 and code(r) == "ACCOUNT_DISABLED"

    username, password = await create_admin()
    a = await admin_login(client, username, password)
    await set_admin(username, active=False)  # disabled while logged in: blocked on the next request
    r = await client.get("/api/admin/me", headers=a.headers)
    assert r.status_code == 403 and code(r) == "ACCOUNT_DISABLED"


async def test_admin_login_is_audited(client):
    username, password = await create_admin()
    await admin_login(client, username, password)
    async with get_sessionmaker()() as s:
        actions = (await s.scalars(
            select(AuditLog.action).join(Admin, Admin.id == AuditLog.admin_id).where(Admin.username == username)
        )).all()
    assert actions == ["login"]


async def test_admin_refresh_and_logout(client):
    username, password = await create_admin()
    a = await admin_login(client, username, password)
    r = await client.post("/api/admin/auth/refresh", json={"refreshToken": a.refresh})
    assert r.status_code == 200
    refresh = r.json()["refreshToken"]
    assert (await client.post("/api/admin/auth/logout", json={"refreshToken": refresh})).status_code == 204
    assert (await client.post("/api/admin/auth/refresh", json={"refreshToken": refresh})).status_code == 401


# ---------------------------------------------------------------- roles

def roles_in_admin_jsx() -> dict[str, tuple[str, list[str], bool]]:
    """Read NAV and ROLES from Admin.jsx (the admin panel's own permission table)."""
    src = ADMIN_JSX.read_text(encoding="utf-8")
    nav = re.findall(r"\['([^']+)', '[^']*'\]", re.search(r"const NAV = \[(.*?)\];", src, re.DOTALL).group(1))
    block = re.search(r"export const ROLES = \{(.*?)\n\};", src, re.DOTALL).group(1)
    roles = {}
    for name, label, expr, write in re.findall(
        r"(\w+): \{ label: '([^']+)', sections: (.+?), write: (true|false) \}", block
    ):
        if expr.startswith("NAV.map"):
            excluded = re.findall(r"'([^']+)'", expr)
            sections = [n for n in nav if n not in excluded]
        else:
            sections = re.findall(r"'([^']+)'", expr)
        roles[name] = (label, sections, write == "true")
    return roles


@pytest.mark.skipif(not ADMIN_JSX.exists(), reason="frontend folder not present")
def test_roles_match_admin_jsx():
    jsx = roles_in_admin_jsx()
    assert set(jsx) == {r.value for r in AdminRole}
    for name, expected in jsx.items():
        role = ROLES[AdminRole(name)]
        assert (role.label, [s.value for s in role.sections], role.write) == expected, name


@pytest.fixture(scope="module")
def permission_routes(app):
    async def ok():
        return {"ok": True}

    for section in Section:
        for mode in ("read", "write"):
            app.add_api_route(
                f"/__test__/perm/{section.name}/{mode}", ok, methods=["GET"],
                dependencies=[require(section, write=mode == "write")],
            )


@pytest.mark.parametrize("role", list(AdminRole))
async def test_every_section_and_mode_follows_the_role(client, permission_routes, role):
    username, password = await create_admin(role=role)
    a = await admin_login(client, username, password)
    rules = ROLES[role]
    for section in Section:
        for mode in ("read", "write"):
            allowed = section in rules.sections and (rules.write or mode == "read")
            r = await client.get(f"/__test__/perm/{section.name}/{mode}", headers=a.headers)
            assert r.status_code == (200 if allowed else 403), (role, section, mode)
