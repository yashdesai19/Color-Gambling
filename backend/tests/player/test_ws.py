"""WebSocket /ws/{room}: hello, ticks, event forwarding, token checks, close codes."""

import asyncio

import pytest
from sqlalchemy import update

from app.core.db import get_sessionmaker
from app.core.periods import round_at
from app.models import User
from app.schemas.common import from_ms
from app.services import events
from tests.factories import register
from tests.player.helpers import me
from tests.player.wsclient import Closed, connect


async def settle() -> None:
    await asyncio.sleep(0.3)  # let the hub's subscription reach Redis before publishing


async def test_hello_then_ticks(app):
    async with connect(app, "/ws/sky") as ws:
        hello = await ws.receive()
        assert hello["type"] == "hello" and hello["room"] == "sky" and hello["seedHash"] is None
        window = round_at(from_ms(hello["serverNow"]))
        assert hello["period"] == window.period
        assert hello["lockAt"] == hello["endsAt"] - 30_000  # default lockSec
        tick = await ws.receive_type("tick")
        assert tick["serverNow"] % 1000 < 500  # sent just after a whole second
        assert set(tick) == {"type", "serverNow", "period", "endsAt", "lockAt"}


async def test_unknown_room_is_closed_4404(app):
    with pytest.raises(Closed) as closed:
        async with connect(app, "/ws/moon") as ws:
            await ws.receive()
    assert closed.value.code == 4404


async def test_bad_token_is_closed_4401(app):
    with pytest.raises(Closed) as closed:
        async with connect(app, "/ws/sky?token=not-a-jwt") as ws:
            await ws.receive()
    assert closed.value.code == 4401


async def test_ended_session_is_closed_4401(app, client):
    p = await register(client)
    async with get_sessionmaker()() as s, s.begin():
        await s.execute(update(User).where(User.mobile == p.mobile).values(token_version=User.token_version + 1))
    with pytest.raises(Closed) as closed:
        async with connect(app, f"/ws/sky?token={p.access}") as ws:
            await ws.receive()
    assert closed.value.code == 4401


async def test_room_and_all_events_reach_watchers(app):
    async with connect(app, "/ws/ember") as ember, connect(app, "/ws/sky") as sky:
        await settle()
        await events.publish_room("ember", {"type": "round_locked", "room": "ember", "period": "20261211001"})
        await events.publish_all({"type": "notice_new"})
        assert (await ember.receive_type("round_locked"))["period"] == "20261211001"
        assert await ember.receive_type("notice_new") == {"type": "notice_new"}
        assert await sky.receive_type("notice_new") == {"type": "notice_new"}  # sky got no round_locked before it
        with pytest.raises(TimeoutError):
            await sky.receive_type("round_locked", timeout=1.5)


async def test_user_events_only_reach_that_player(app, client):
    a, b = await register(client), await register(client)
    a_id = (await me(client, a))["id"]
    async with (
        connect(app, f"/ws/sky?token={a.access}") as sock_a,
        connect(app, f"/ws/sky?token={b.access}") as sock_b,
        connect(app, "/ws/sky") as anonymous,
    ):
        await settle()
        await events.publish_user(a_id, {"type": "balance", "coins": 1010, "delta": 10, "reason": "gift_code"})
        assert (await sock_a.receive_type("balance"))["coins"] == 1010
        for other in (sock_b, anonymous):
            with pytest.raises(TimeoutError):
                await other.receive_type("balance", timeout=1.5)


async def test_hub_unsubscribes_when_the_last_socket_leaves(app):
    from app.services.player.hub import get_hub

    async with connect(app, "/ws/nova"):
        await settle()
        assert events.room_channel("nova") in get_hub()._listeners
    await asyncio.sleep(0.2)
    assert events.room_channel("nova") not in get_hub()._listeners
