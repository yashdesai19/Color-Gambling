"""The shared API conventions from WORKSPLIT.md: error format, camelCase, epoch ms, coins, pages."""

from datetime import UTC, datetime
from decimal import Decimal

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError

from app.core.errors import AppError, NotFound, install_error_handlers
from app.schemas.common import ApiModel, Coins, EpochMs, Page, PositiveCoins, from_ms, to_ms


class BetIn(ApiModel):
    room_id: str
    amount: PositiveCoins


class Row(ApiModel):
    created_at: EpochMs
    settled_at: EpochMs | None = None
    payout: Coins


@pytest.fixture
async def demo():
    app = FastAPI()
    install_error_handlers(app)

    @app.post("/bet")
    async def bet(body: BetIn):
        if body.amount > 100:
            raise AppError("Insufficient balance", code="INSUFFICIENT_BALANCE")
        return Row(created_at=datetime(2026, 1, 1, tzinfo=UTC), payout=body.amount)

    @app.get("/missing")
    async def missing():
        raise NotFound("Bet not found")

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


async def test_app_error_format(demo):
    r = await demo.post("/bet", json={"roomId": "sky", "amount": 150})
    assert r.status_code == 400
    assert r.json() == {"error": {"code": "INSUFFICIENT_BALANCE", "message": "Insufficient balance", "details": {}}}


async def test_not_found_subclass(demo):
    r = await demo.get("/missing")
    assert r.status_code == 404
    assert r.json()["error"] == {"code": "NOT_FOUND", "message": "Bet not found", "details": {}}


@pytest.mark.parametrize("amount", [-5, 0, 10.123])
async def test_validation_error_format(demo, amount):
    r = await demo.post("/bet", json={"roomId": "sky", "amount": amount})
    assert r.status_code == 422
    err = r.json()["error"]
    assert err["code"] == "VALIDATION_ERROR"
    assert err["message"].startswith("amount: ")


async def test_response_is_camel_case_with_ms_and_numbers(demo):
    r = await demo.post("/bet", json={"roomId": "sky", "amount": 19.6})
    assert r.status_code == 200
    assert r.json() == {"createdAt": to_ms(datetime(2026, 1, 1, tzinfo=UTC)), "settledAt": None, "payout": 19.6}


async def test_unknown_route_uses_error_format(client):
    r = await client.get("/api/does-not-exist")
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "NOT_FOUND"


def test_epoch_ms_is_exact_and_round_trips():
    dt = datetime(2026, 12, 10, 12, 0, 0, 999000, tzinfo=UTC)
    ms = to_ms(dt)
    assert ms % 1000 == 999
    assert from_ms(ms) == dt
    assert Row.model_validate({"createdAt": ms, "payout": 1}).created_at == dt


def test_coins_keep_two_decimals():
    assert BetIn(room_id="sky", amount=10.12).amount == Decimal("10.12")
    with pytest.raises(ValidationError):
        BetIn(room_id="sky", amount=10.123)


def test_page_shape():
    page = Page[Row](items=[Row(created_at=from_ms(0), payout=Decimal(0))], total=1, page=1, size=25)
    assert page.model_dump(mode="json") == {
        "items": [{"createdAt": 0, "settledAt": None, "payout": 0.0}], "total": 1, "page": 1, "size": 25,
    }
