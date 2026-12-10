"""Small helpers for Chat 2's player tests (see also tests/factories.py from Chat 1)."""

from httpx import AsyncClient, Response

from tests.factories import Login


def code(r: Response) -> str:
    return r.json()["error"]["code"]


async def me(client: AsyncClient, player: Login) -> dict:
    r = await client.get("/api/me", headers=player.headers)
    assert r.status_code == 200, r.text
    return r.json()
