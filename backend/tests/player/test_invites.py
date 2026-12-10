"""GET /api/invites."""

from app.services.player.invites import mask_mobile
from tests.factories import register
from tests.player.helpers import me


async def test_lists_people_i_invited(client):
    inviter = await register(client)
    invite_code = (await me(client, inviter))["inviteCode"]
    first = await register(client, invite_code=invite_code)
    second = await register(client, invite_code=invite_code.lower())  # codes are not case-sensitive
    await register(client)  # not invited

    r = await client.get("/api/invites", headers=inviter.headers)
    assert r.status_code == 200
    body = r.json()
    assert body["total"] == 2
    assert [i["phone"] for i in body["items"]] == [mask_mobile(second.mobile), mask_mobile(first.mobile)]  # newest first
    assert body["items"][0]["id"] == (await me(client, second))["id"]
    assert set(body["items"][0]) == {"id", "phone", "at"}

    assert (await client.get("/api/invites", headers=first.headers)).json()["total"] == 0


def test_mask_mobile():
    assert mask_mobile("9812345210") == "98*****210"
    assert mask_mobile("12345") == "*****"
