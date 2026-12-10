"""GET/POST /api/complaints."""

import pytest

from tests.factories import register
from tests.player.helpers import code

GOOD = {"type": "Order issue", "outId": "20261210123", "whatsapp": "+91 98765 43210", "description": "  My order did not settle  "}


async def test_create_and_list(client):
    p = await register(client)
    r = await client.post("/api/complaints", json=GOOD, headers=p.headers)
    assert r.status_code == 201
    created = r.json()
    assert isinstance(created["id"], int) and isinstance(created["createdAt"], int)
    assert {k: created[k] for k in ("type", "outId", "whatsapp", "description", "status", "reply", "repliedAt")} == {
        "type": "Order issue", "outId": "20261210123", "whatsapp": "+91 98765 43210",
        "description": "My order did not settle", "status": "wait", "reply": "", "repliedAt": None,
    }
    listed = (await client.get("/api/complaints", headers=p.headers)).json()
    assert listed["total"] == 1 and listed["items"] == [created]
    assert (await client.get("/api/complaints?status=wait", headers=p.headers)).json()["total"] == 1
    assert (await client.get("/api/complaints?status=completed", headers=p.headers)).json()["total"] == 0


async def test_only_the_minimum_is_required(client):
    p = await register(client)
    r = await client.post("/api/complaints", json={"type": "Suggestion", "description": "Add dark mode"}, headers=p.headers)
    assert r.status_code == 201 and r.json()["outId"] == "" and r.json()["whatsapp"] == ""


async def test_complaints_are_private(client):
    a, b = await register(client), await register(client)
    await client.post("/api/complaints", json=GOOD, headers=a.headers)
    assert (await client.get("/api/complaints", headers=b.headers)).json() == {"items": [], "total": 0, "page": 1, "size": 25}


@pytest.mark.parametrize(
    ("change", "field"),
    [
        ({"type": "Refund please"}, "type"),
        ({"description": "hey"}, "description"),
        ({"description": "x" * 2001}, "description"),
        ({"whatsapp": "call me"}, "whatsapp"),
        ({"outId": "x" * 61}, "outId"),
    ],
)
async def test_validation(client, change, field):
    p = await register(client)
    r = await client.post("/api/complaints", json={**GOOD, **change}, headers=p.headers)
    assert r.status_code == 422 and r.json()["error"]["message"].startswith(f"{field}: ")


async def test_bad_status_filter(client):
    p = await register(client)
    assert (await client.get("/api/complaints?status=open", headers=p.headers)).status_code == 422


async def test_at_most_five_per_hour(client):
    p = await register(client)
    for _ in range(5):
        assert (await client.post("/api/complaints", json=GOOD, headers=p.headers)).status_code == 201
    r = await client.post("/api/complaints", json=GOOD, headers=p.headers)
    assert r.status_code == 429 and code(r) == "RATE_LIMITED"
    assert (await client.get("/api/complaints", headers=p.headers)).json()["total"] == 5
