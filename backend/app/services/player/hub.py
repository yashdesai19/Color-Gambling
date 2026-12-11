"""Fan-out of Redis pub/sub events to local WebSockets. Owned by Chat 2.

One pub/sub connection per process, whatever the number of sockets: channels are subscribed while at least one
local listener needs them. Each listener gets its own bounded queue, so one slow client never blocks the others.
"""

import asyncio
import contextlib
import json
import logging
from collections import defaultdict

from app.core.redis import get_redis

log = logging.getLogger(__name__)
QUEUE_MAX = 200


class Overflow(Exception):
    """The client did not keep up; its socket is closed."""


class Listener:
    def __init__(self) -> None:
        self.queue: asyncio.Queue[dict] = asyncio.Queue(QUEUE_MAX)
        self.overflowed = False

    def put(self, event: dict) -> None:
        try:
            self.queue.put_nowait(event)
        except asyncio.QueueFull:
            self.overflowed = True

    async def get(self) -> dict:
        if self.overflowed:
            raise Overflow
        return await self.queue.get()


class Hub:
    def __init__(self) -> None:
        self._listeners: dict[str, set[Listener]] = defaultdict(set)
        self._pubsub = None
        self._reader: asyncio.Task | None = None
        self._lock = asyncio.Lock()

    async def add(self, listener: Listener, channels: list[str]) -> None:
        async with self._lock:
            if self._pubsub is None:
                self._pubsub = get_redis().pubsub(ignore_subscribe_messages=True)
            new = [c for c in channels if not self._listeners[c]]
            for c in channels:
                self._listeners[c].add(listener)
            if new:
                await self._pubsub.subscribe(*new)
            if self._reader is None or self._reader.done():
                self._reader = asyncio.create_task(self._read())

    async def remove(self, listener: Listener, channels: list[str]) -> None:
        async with self._lock:
            gone = []
            for c in channels:
                self._listeners[c].discard(listener)
                if not self._listeners[c]:
                    del self._listeners[c]
                    gone.append(c)
            if gone and self._pubsub is not None:
                with contextlib.suppress(Exception):
                    await self._pubsub.unsubscribe(*gone)

    async def _read(self) -> None:
        while True:
            try:
                msg = await self._pubsub.get_message(timeout=1.0)
            except asyncio.CancelledError:
                raise
            except Exception:  # Redis hiccup: wait, then keep reading (subscriptions are restored by redis-py)
                log.exception("pub/sub read failed")
                await asyncio.sleep(1)
                continue
            if not msg or msg.get("type") != "message":
                if not self._listeners:
                    await asyncio.sleep(0.2)
                continue
            try:
                event = json.loads(msg["data"])
            except (TypeError, ValueError):
                continue
            for listener in list(self._listeners.get(msg["channel"], ())):
                listener.put(event)

    async def close(self) -> None:
        if self._reader:
            self._reader.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await self._reader
        if self._pubsub is not None:
            with contextlib.suppress(Exception):
                await self._pubsub.aclose()
        self._listeners.clear()
        self._pubsub, self._reader = None, None


_hubs: dict[int, Hub] = {}


def get_hub() -> Hub:
    """One hub per event loop (tests run their own loop)."""
    loop = id(asyncio.get_running_loop())
    if loop not in _hubs:
        _hubs[loop] = Hub()
    return _hubs[loop]
