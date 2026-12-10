"""GET /api/messages, POST /api/messages/{id}/read, GET /api/notices, POST /api/notices/{id}/seen.

Messages and notices are created straight in the database here, because the admin API that creates them
is Chat 1's Step 8.
"""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import delete

from app.core.db import get_sessionmaker
from app.models import Message, MessageRecipient, Notice
from app.models.enums import Audience, NoticeType
from app.schemas.common import to_ms
from tests.factories import register
from tests.player.helpers import code, me

T0 = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
async def empty_inbox(app):
    """Messages to everyone are visible to every player, so each test starts from an empty inbox."""
    async with get_sessionmaker()() as s, s.begin():
        await s.execute(delete(Message))
        await s.execute(delete(Notice))


async def add_message(title: str, *, to: list[int] | None = None, at: datetime = T0) -> int:
    async with get_sessionmaker()() as s, s.begin():
        msg = Message(audience=Audience.all if to is None else Audience.list, title=title, body=f"{title}!", created_at=at)
        s.add(msg)
        await s.flush()
        s.add_all(MessageRecipient(message_id=msg.id, user_id=uid) for uid in to or [])
        return msg.id


async def add_notice(title: str, *, kind: NoticeType = NoticeType.bell, at: datetime = T0, **values) -> int:
    async with get_sessionmaker()() as s, s.begin():
        notice = Notice(type=kind, title=title, body=f"{title}!", created_at=at, **values)
        s.add(notice)
        await s.flush()
        return notice.id


# ---------------------------------------------------------------- messages

async def test_inbox_has_broadcasts_and_my_own_messages(client):
    a, b = await register(client), await register(client)
    a_id, b_id = (await me(client, a))["id"], (await me(client, b))["id"]
    await add_message("To everyone", at=T0)
    for_a = await add_message("For A", to=[a_id], at=T0 + timedelta(minutes=1))
    await add_message("For B", to=[b_id], at=T0 + timedelta(minutes=2))

    r = await client.get("/api/messages", headers=a.headers)
    assert r.status_code == 200
    body = r.json()
    assert [m["title"] for m in body["items"]] == ["For A", "To everyone"]  # newest first, no "For B"
    assert (body["total"], body["unread"], body["page"], body["size"]) == (2, 2, 1, 25)
    assert body["items"][0] == {"id": for_a, "title": "For A", "body": "For A!", "at": to_ms(T0 + timedelta(minutes=1)), "read": False}


async def test_read_marks_only_my_copy(client):
    a, b = await register(client), await register(client)
    msg = await add_message("Hello all")
    for _ in range(2):  # repeating is harmless
        r = await client.post(f"/api/messages/{msg}/read", headers=a.headers)
        assert r.status_code == 204
    a_box = (await client.get("/api/messages", headers=a.headers)).json()
    b_box = (await client.get("/api/messages", headers=b.headers)).json()
    assert a_box["unread"] == 0 and a_box["items"][0]["read"] is True
    assert b_box["unread"] == 1 and b_box["items"][0]["read"] is False


async def test_cannot_read_a_message_that_is_not_mine(client):
    a, b = await register(client), await register(client)
    for_b = await add_message("Secret", to=[(await me(client, b))["id"]])
    r = await client.post(f"/api/messages/{for_b}/read", headers=a.headers)
    assert r.status_code == 404 and code(r) == "NOT_FOUND"
    r = await client.post("/api/messages/999999999/read", headers=a.headers)
    assert r.status_code == 404
    r = await client.post("/api/messages/0/read", headers=a.headers)
    assert r.status_code == 422


async def test_messages_are_paged(client):
    p = await register(client)
    for i in range(3):
        await add_message(f"M{i}", at=T0 + timedelta(minutes=i))
    first = (await client.get("/api/messages?page=1&size=2", headers=p.headers)).json()
    second = (await client.get("/api/messages?page=2&size=2", headers=p.headers)).json()
    assert [m["title"] for m in first["items"]] == ["M2", "M1"] and [m["title"] for m in second["items"]] == ["M0"]
    assert first["total"] == second["total"] == 3 and first["unread"] == second["unread"] == 3
    assert (await client.get("/api/messages?size=101", headers=p.headers)).status_code == 422


# ---------------------------------------------------------------- notices

async def test_only_active_notices_are_listed(client):
    p = await register(client)
    now = datetime.now(UTC)
    bell = await add_notice("Bell", at=now - timedelta(minutes=2))
    popup = await add_notice(
        "Popup", kind=NoticeType.popup, at=now - timedelta(minutes=1),
        start_at=now - timedelta(hours=1), end_at=now + timedelta(hours=1),
    )
    await add_notice("Switched off", active=False)
    await add_notice("Ended", end_at=now - timedelta(minutes=1))
    await add_notice("Not yet", start_at=now + timedelta(hours=1))

    r = await client.get("/api/notices", headers=p.headers)
    assert r.status_code == 200
    assert [(n["id"], n["type"], n["title"], n["seen"]) for n in r.json()] == [
        (popup, "popup", "Popup", False),
        (bell, "bell", "Bell", False),
    ]


async def test_seen_is_per_player(client):
    a, b = await register(client), await register(client)
    popup = await add_notice("Welcome", kind=NoticeType.popup)
    for _ in range(2):
        assert (await client.post(f"/api/notices/{popup}/seen", headers=a.headers)).status_code == 204
    assert (await client.get("/api/notices", headers=a.headers)).json()[0]["seen"] is True
    assert (await client.get("/api/notices", headers=b.headers)).json()[0]["seen"] is False
    r = await client.post("/api/notices/999999999/seen", headers=a.headers)
    assert r.status_code == 404 and code(r) == "NOT_FOUND"
