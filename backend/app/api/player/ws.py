"""WebSocket /ws/{room}?token=<accessToken>. Owned by Chat 2. Events: WORKSPLIT.md, "WebSocket events".

- Anyone may watch a room; with a valid player token the socket also carries that player's own events.
- Sends `hello` on connect, then a `tick` at every whole second, both computed from round_at().
- Close codes: 4401 bad or expired token (the client refreshes and reconnects), 4404 unknown room,
  1013 client too slow to read its events.
"""

import asyncio
import contextlib
from datetime import UTC, datetime

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from sqlalchemy import select

from app.core.db import get_sessionmaker
from app.core.errors import AppError
from app.core.periods import round_at
from app.core.security import decode_token
from app.models import User
from app.schemas.common import to_ms
from app.schemas.settings import ROOM_IDS
from app.services import events
from app.services.player.hub import Listener, Overflow, get_hub
from app.services.settings import get_game_settings

router = APIRouter()

WS_BAD_TOKEN, WS_UNKNOWN_ROOM, WS_TOO_SLOW = 4401, 4404, 1013


async def player_id_for(token: str) -> int | None:
    """The player behind an access token, or None if it is invalid, expired, ended or the account is disabled."""
    try:
        claims = decode_token(token, aud="player", typ="access")
    except AppError:
        return None
    async with get_sessionmaker()() as session:
        row = (
            await session.execute(
                select(User.id, User.token_version, User.disabled, User.deleted_at).where(User.id == int(claims["sub"]))
            )
        ).one_or_none()
    if row is None or row.token_version != claims["tv"] or row.disabled or row.deleted_at is not None:
        return None
    return row.id


async def clock_event(kind: str, room: str, lock_sec: int) -> dict:
    now = datetime.now(UTC)
    window = round_at(now)
    event = {
        "type": kind, "serverNow": to_ms(now), "period": window.period,
        "endsAt": to_ms(window.ends_at), "lockAt": to_ms(window.lock_at(lock_sec)),
    }
    if kind == "hello":
        event |= {"room": room, "seedHash": None}  # the round engine (Step 5) fills it via round_new
    return event


@router.websocket("/ws/{room}")
async def room_socket(ws: WebSocket, room: str, token: str | None = None) -> None:
    await ws.accept()
    if room not in ROOM_IDS:
        await ws.close(WS_UNKNOWN_ROOM, "Unknown room")
        return
    user_id = None
    if token:
        user_id = await player_id_for(token)
        if user_id is None:
            await ws.close(WS_BAD_TOKEN, "Bad or expired token")
            return

    channels = [events.room_channel(room), events.all_channel()]
    if user_id is not None:
        channels.append(events.user_channel(user_id))
    hub, listener = get_hub(), Listener()
    await hub.add(listener, channels)
    lock_sec = (await get_game_settings()).lock_sec

    async def ticker() -> None:
        while True:
            now_ms = to_ms(datetime.now(UTC))
            await asyncio.sleep((1000 - now_ms % 1000) / 1000 + 0.005)
            await ws.send_json(await clock_event("tick", room, lock_sec))

    async def forwarder() -> None:
        nonlocal lock_sec
        while True:
            event = await listener.get()
            if event.get("type") == "settings_changed":
                lock_sec = (await get_game_settings()).lock_sec
            await ws.send_json(event)

    async def reader() -> None:  # clients send nothing; this notices the disconnect
        while True:
            await ws.receive_text()

    tasks = []
    try:
        await ws.send_json(await clock_event("hello", room, lock_sec))
        tasks = [asyncio.create_task(t()) for t in (ticker, forwarder, reader)]
        done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for t in done:
            if isinstance(t.exception(), Overflow):
                await ws.close(WS_TOO_SLOW, "Too slow")
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        for t in tasks:
            t.cancel()
        for t in tasks:
            with contextlib.suppress(BaseException):
                await t
        await hub.remove(listener, channels)
