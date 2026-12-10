async def test_health_ok(client):
    r = await client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["db"] is True
    assert body["redis"] is True
    assert body["status"] == "ok"
    assert body["env"] == "test"
