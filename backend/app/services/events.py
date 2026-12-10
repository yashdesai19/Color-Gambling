"""Real-time events over Redis pub/sub, owned by Chat 1. Chat 2's WebSocket forwards them (see WORKSPLIT.md).

Publish only AFTER the transaction that caused the event has committed. A failed publish is logged, never raised:
the change itself already happened, and clients resync from the REST API.
Channel names include settings.EVENTS_PREFIX ("ev" in dev/prod, a per-slot prefix in tests): always build them with
room_channel() / user_channel() / all_channel().
"""

import asyncio
import json
import logging
from collections.abc import Coroutine
from datetime import datetime
from decimal import Decimal
from typing import Any

from redis.exceptions import RedisError

from app.core.config import get_settings
from app.core.redis import get_redis
from app.schemas.common import to_ms

log = logging.getLogger(__name__)
_background: set[asyncio.Task] = set()


def room_channel(room: str) -> str:
    return f"{get_settings().EVENTS_PREFIX}:room:{room}"


def user_channel(user_id: int) -> str:
    return f"{get_settings().EVENTS_PREFIX}:user:{user_id}"


def all_channel() -> str:
    return f"{get_settings().EVENTS_PREFIX}:all"


def _json_default(value: Any) -> Any:
    if isinstance(value, Decimal):
        return float(value)  # coins are JSON numbers
    if isinstance(value, datetime):
        return to_ms(value)  # timestamps are epoch ms
    raise TypeError(f"Cannot send {type(value).__name__} in an event")


def encode(event: dict[str, Any]) -> str:
    if "type" not in event:
        raise ValueError("an event needs a 'type'")
    return json.dumps(event, default=_json_default, separators=(",", ":"))


async def publish(channel: str, event: dict[str, Any]) -> None:
    payload = encode(event)
    try:
        await get_redis().publish(channel, payload)
    except (RedisError, OSError):
        log.exception("could not publish %s to %s", event.get("type"), channel)


async def publish_room(room: str, event: dict[str, Any]) -> None:
    await publish(room_channel(room), event)


async def publish_user(user_id: int, event: dict[str, Any]) -> None:
    await publish(user_channel(user_id), event)


async def publish_all(event: dict[str, Any]) -> None:
    await publish(all_channel(), event)


def schedule(publishing: Coroutine[Any, Any, None]) -> None:
    """Publish in the background; used from sync hooks such as the ledger's after-commit hook."""
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        publishing.close()
        log.warning("no running event loop: event dropped")
        return
    task = loop.create_task(publishing)
    _background.add(task)
    task.add_done_callback(_background.discard)


async def drain() -> None:
    """Wait for background publishes (tests, shutdown)."""
    while _background:
        await asyncio.gather(*list(_background), return_exceptions=True)
