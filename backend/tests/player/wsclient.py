"""A tiny in-process WebSocket client: drives the ASGI app directly, on the test's own event loop."""

import asyncio
import json
from contextlib import asynccontextmanager


class Closed(Exception):
    def __init__(self, code: int):
        super().__init__(f"closed with {code}")
        self.code = code


class WsClient:
    def __init__(self) -> None:
        self.to_app: asyncio.Queue = asyncio.Queue()
        self.from_app: asyncio.Queue = asyncio.Queue()

    async def receive(self, timeout: float = 3.0) -> dict:
        msg = await asyncio.wait_for(self.from_app.get(), timeout)
        if msg["type"] == "websocket.close":
            raise Closed(msg.get("code", 1000))
        return json.loads(msg["text"])

    async def receive_type(self, kind: str, timeout: float = 5.0) -> dict:
        """Skip ticks and other events until one of type `kind` arrives."""
        async with asyncio.timeout(timeout):
            while (event := await self.receive(timeout)).get("type") != kind:
                pass
        return event


@asynccontextmanager
async def connect(app, path: str):
    """Yields a WsClient after the server accepted; raises Closed if the server closed instead."""
    client = WsClient()
    raw_path, _, query = path.partition("?")
    scope = {
        "type": "websocket", "asgi": {"version": "3.0"}, "scheme": "ws", "path": raw_path, "raw_path": raw_path.encode(),
        "query_string": query.encode(), "root_path": "", "headers": [], "server": ("test", 80),
        "client": ("127.0.0.1", 5000), "subprotocols": [], "state": {},
    }
    await client.to_app.put({"type": "websocket.connect"})

    async def send(message: dict) -> None:
        if message["type"] in ("websocket.send", "websocket.close", "websocket.accept"):
            await client.from_app.put(message)

    task = asyncio.create_task(app(scope, client.to_app.get, send))
    try:
        accepted = await asyncio.wait_for(client.from_app.get(), 3)
        assert accepted["type"] == "websocket.accept", accepted
        yield client
    finally:
        await client.to_app.put({"type": "websocket.disconnect", "code": 1000})
        try:
            await asyncio.wait_for(task, 3)
        except (TimeoutError, asyncio.CancelledError):
            task.cancel()
