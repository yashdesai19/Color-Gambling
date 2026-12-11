"""Shared pytest setup, owned by Chat 1 (see WORKSPLIT.md).

Each chat runs its tests in its own slot, so parallel runs never wipe each other:

    TEST_SLOT=admin  (default)  database colorrush_test         redis db 1   Chat 1: core + admin
    TEST_SLOT=player            database colorrush_test_player  redis db 2   Chat 2: player

At the start of every run the slot's database is created if missing, then reset with
`alembic downgrade base` + `alembic upgrade head`, and the slot's Redis db is emptied.

Helpers for both chats: tests/factories.py (register players, create and log in admins), plus two probe routes
on the test app: GET /__test__/whoami (player token) and GET /__test__/admin-whoami (admin token).
Tests that change settings or content use the `restore_settings` fixture (puts the game.js defaults back).
"""

import asyncio
import os
import subprocess
import sys
import threading
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import asyncpg
from dotenv import dotenv_values
from sqlalchemy.engine import make_url

BACKEND_DIR = Path(__file__).resolve().parents[1]
SLOTS = {"admin": ("colorrush_test", 1), "player": ("colorrush_test_player", 2)}

SLOT = os.environ.get("TEST_SLOT", "admin")
if SLOT not in SLOTS:
    raise RuntimeError(f"Unknown TEST_SLOT={SLOT!r}; use one of: {', '.join(SLOTS)}")

_env = dotenv_values(BACKEND_DIR / ".env")
_db_name, _redis_db = SLOTS[SLOT]
_base_db = (
    os.environ.get("TEST_DATABASE_URL")
    or _env.get("TEST_DATABASE_URL")
    or "postgresql+asyncpg://colorrush:colorrush@localhost:5442/colorrush_test"
)
TEST_DB = make_url(_base_db).set(database=_db_name).render_as_string(hide_password=False)
_redis = urlsplit(os.environ.get("REDIS_URL") or _env.get("REDIS_URL") or "redis://localhost:6390/0")
TEST_REDIS = urlunsplit(_redis._replace(path=f"/{_redis_db}"))

# Point the app at the slot's database / redis db before anything imports app settings.
os.environ["DATABASE_URL"] = TEST_DB
os.environ["REDIS_URL"] = TEST_REDIS
os.environ["ENV"] = "test"
os.environ["BCRYPT_ROUNDS"] = "4"  # fast hashing in tests
os.environ["SCHEDULER_ENABLED"] = "false"  # tests drive the round engine by hand
os.environ["EVENTS_PREFIX"] = f"test-{SLOT}"  # pub/sub channels are shared by all Redis dbs: keep tests apart

import pytest
import redis
from httpx import ASGITransport, AsyncClient


def ensure_database(db_url: str) -> None:
    """CREATE DATABASE if it does not exist yet (runs in a thread so pytest-asyncio's loop is untouched)."""
    url = make_url(db_url)

    async def run() -> None:
        conn = await asyncpg.connect(
            user=url.username, password=url.password, host=url.host, port=url.port, database="postgres"
        )
        try:
            if not await conn.fetchval("SELECT 1 FROM pg_database WHERE datname = $1", url.database):
                await conn.execute(f'CREATE DATABASE "{url.database}"')
        finally:
            await conn.close()

    errors: list[BaseException] = []

    def target() -> None:
        try:
            asyncio.run(run())
        except BaseException as exc:  # noqa: BLE001 - re-raised in the caller's thread below
            errors.append(exc)

    thread = threading.Thread(target=target)
    thread.start()
    thread.join()
    if errors:
        raise errors[0]


def alembic(*args: str, db_url: str = TEST_DB) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "alembic", "-x", f"db_url={db_url}", *args],
        cwd=BACKEND_DIR, capture_output=True, text=True, check=False,
    )


@pytest.fixture(scope="session", autouse=True)
def migrated_db():
    ensure_database(TEST_DB)
    for step in (("downgrade", "base"), ("upgrade", "head")):
        result = alembic(*step)
        assert result.returncode == 0, result.stderr
    with redis.Redis.from_url(TEST_REDIS) as r:
        r.flushdb()
    yield


@pytest.fixture(scope="session")
async def app():
    from app.api.deps import CurrentAdmin, CurrentUser
    from app.main import create_app

    application = create_app()

    @application.get("/__test__/whoami")
    async def whoami(user: CurrentUser):
        return {"id": user.id, "mobile": user.mobile}

    @application.get("/__test__/admin-whoami")
    async def admin_whoami(admin: CurrentAdmin):
        return {"id": admin.id, "username": admin.username, "role": admin.role.value}

    async with application.router.lifespan_context(application):
        yield application


@pytest.fixture
async def client(app):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


@pytest.fixture
async def restore_settings(app):
    """Use in any test that changes settings or content: afterwards the game.js defaults are back."""
    from sqlalchemy import delete

    from app.core.db import get_sessionmaker
    from app.core.redis import get_redis
    from app.models import ContentRow, SettingRow
    from app.services.settings import CONTENT_CACHE, SETTINGS_CACHE

    yield
    async with get_sessionmaker()() as session, session.begin():
        await session.execute(delete(SettingRow))
        await session.execute(delete(ContentRow))
    await get_redis().delete(SETTINGS_CACHE, CONTENT_CACHE)


@pytest.fixture
async def boss(client):
    """A super admin, logged in (settings changes need it)."""
    from app.models.enums import AdminRole
    from tests.factories import admin_login, create_admin

    username, password = await create_admin(role=AdminRole.super)
    return await admin_login(client, username, password)
