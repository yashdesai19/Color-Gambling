"""Admin settings and content: partial saves, validation, cache write-through, audit, events, permissions."""

import asyncio
import json

import pytest
from sqlalchemy import func, select

from app.core.db import get_sessionmaker
from app.core.redis import get_redis
from app.models import AuditLog, SettingRow
from app.models.enums import AdminRole
from app.services.events import all_channel
from app.services.settings import SETTINGS_CACHE
from tests.factories import admin_login, create_admin


@pytest.fixture
async def boss(client):
    username, password = await create_admin(role=AdminRole.super)
    return await admin_login(client, username, password)


async def put(client, admin, path: str, body: dict):
    return await client.put(f"/api/admin/{path}", json=body, headers=admin.headers)


async def stored_keys() -> set[str]:
    async with get_sessionmaker()() as s:
        return set((await s.scalars(select(SettingRow.key))).all())


async def audit_count(action: str) -> int:
    async with get_sessionmaker()() as s:
        return await s.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.action == action))


async def test_partial_save_keeps_everything_else(client, boss, restore_settings):
    r = await put(client, boss, "settings", {"fee": 0.03, "rooms": {"nova": {"enabled": False}}})
    assert r.status_code == 200, r.text
    s = r.json()["settings"]
    assert (s["fee"], s["lockSec"]) == (0.03, 30)
    assert s["rooms"]["nova"] == {"name": "Nova", "enabled": False}
    assert s["rooms"]["sky"] == {"name": "Sky", "enabled": True}
    public = (await client.get("/api/settings")).json()
    assert public["fee"] == 0.03 and public["rooms"]["nova"]["enabled"] is False
    assert await stored_keys() == {"fee", "rooms"}  # only what changed is stored


async def test_rtp_follows_the_settings(client, boss, restore_settings):
    r = await client.get("/api/admin/settings", headers=boss.headers)
    assert r.json()["rtp"] == {"color": 0.931, "violet": 0.882, "number": 0.882}
    assert r.json()["defaults"]["fee"] == 0.02
    r = await put(client, boss, "settings", {"multNumber": 10})
    assert r.json()["rtp"]["number"] == 0.98


@pytest.mark.parametrize(
    ("patch", "message_part"),
    [
        ({"fee": 1}, "fee"),
        ({"fee": -0.01}, "fee"),
        ({"lockSec": 180}, "lockSec"),
        ({"lockSec": 0}, "lockSec"),
        ({"minBet": 500, "maxBet": 100}, "maxBet must be at least minBet"),
        ({"maxBet": 5}, "maxBet must be at least minBet"),
        ({"vipLevels": [5, 10]}, "vipLevels must start at 0"),
        ({"vipLevels": [0, 10, 10]}, "vipLevels must start at 0"),
        ({"rooms": {"mars": {"name": "Mars"}}}, "rooms.mars"),
        ({"rooms": {"sky": {"name": ""}}}, "rooms.sky.name"),
        ({"rooms": {"sky": {"colour": "red"}}}, "rooms.sky.colour"),
        ({"multColor": -1}, "multColor"),
        ({"drawPerBets": 0}, "drawPerBets"),
        ({"minBet": 10.123}, "minBet"),
        ({"maintenance": "maybe"}, "maintenance"),
        ({"surprise": 1}, "Unknown setting: surprise"),
    ],
)
async def test_invalid_settings_are_rejected(client, boss, restore_settings, patch, message_part):
    r = await put(client, boss, "settings", patch)
    assert r.status_code == 422, r.text
    assert r.json()["error"]["code"] == "VALIDATION_ERROR"
    assert message_part in r.json()["error"]["message"]
    assert await stored_keys() == set()  # nothing saved


async def test_save_writes_cache_audits_and_publishes(client, boss, restore_settings):
    redis = get_redis()
    pubsub = redis.pubsub()
    await pubsub.subscribe(all_channel())
    await pubsub.get_message(timeout=1)  # subscribe confirmation
    try:
        r = await put(client, boss, "settings", {"maintenance": True})
        assert r.status_code == 200
        message = await pubsub.get_message(ignore_subscribe_messages=True, timeout=2)
        assert json.loads(message["data"]) == {"type": "settings_changed"}
    finally:
        await pubsub.aclose()
    assert json.loads(await redis.get(SETTINGS_CACHE))["maintenance"] is True
    assert (await client.get("/api/settings")).json()["maintenance"] is True
    async with get_sessionmaker()() as s:
        row = await s.scalar(
            select(AuditLog).where(AuditLog.action == "settings saved").order_by(AuditLog.id.desc()).limit(1)
        )
    assert row.details == {"changed": {"maintenance": [False, True]}}


async def test_saving_the_same_values_changes_nothing(client, boss, restore_settings):
    before = await audit_count("settings saved")
    r = await put(client, boss, "settings", {"fee": 0.02, "rooms": {"sky": {"enabled": True}}})
    assert r.status_code == 200
    assert await stored_keys() == set()
    assert await audit_count("settings saved") == before


async def test_two_saves_at_once_both_apply(client, boss, restore_settings):
    # Both change `rooms`; without one-at-a-time saving, the second would overwrite the first.
    r1, r2 = await asyncio.gather(
        put(client, boss, "settings", {"rooms": {"sky": {"enabled": False}}}),
        put(client, boss, "settings", {"rooms": {"nova": {"enabled": False}}}),
    )
    assert r1.status_code == r2.status_code == 200
    rooms = (await client.get("/api/settings")).json()["rooms"]
    assert rooms["sky"]["enabled"] is False and rooms["nova"]["enabled"] is False


async def test_content_save_and_validation(client, boss, restore_settings):
    r = await put(client, boss, "content", {"welcomeTitle": "Hello players"})
    assert r.status_code == 200 and r.json()["content"]["welcomeTitle"] == "Hello players"
    public = (await client.get("/api/content")).json()
    assert public["welcomeTitle"] == "Hello players" and public["bannerTitle"] == "ColorRush"
    for bad in ({"nope": "x"}, {"welcomeTitle": "x" * 201}, {"privacy": 5}):
        r = await put(client, boss, "content", bad)
        assert r.status_code == 422 and r.json()["error"]["code"] == "VALIDATION_ERROR", bad


@pytest.mark.parametrize(
    ("role", "settings_ok", "content_ok"),
    [(AdminRole.super, True, True), (AdminRole.manager, False, True),
     (AdminRole.support, False, False), (AdminRole.viewer, False, False)],
)
async def test_permissions(client, restore_settings, role, settings_ok, content_ok):
    username, password = await create_admin(role=role)
    a = await admin_login(client, username, password)
    for path, ok, body in (("settings", settings_ok, {"fee": 0.02}), ("content", content_ok, {"welcomeTitle": "Hi"})):
        expected = 200 if ok else 403
        assert (await client.get(f"/api/admin/{path}", headers=a.headers)).status_code == expected, (role, path)
        assert (await put(client, a, path, body)).status_code == expected, (role, path)
