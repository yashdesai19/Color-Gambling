"""Settings and content: defaults match game.js, public endpoints, Redis cache, RTP, events encoding."""

import json
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import pytest

from app.core.redis import get_redis
from app.schemas.settings import GameSettings, SiteContent
from app.services import events
from app.services.settings import CONTENT_CACHE, SETTINGS_CACHE, get_content, get_game_settings, rtp_of

REF = json.loads((Path(__file__).parent / "fixtures" / "game_js_reference.json").read_text(encoding="utf-8"))


def test_settings_defaults_match_game_js():
    assert GameSettings().model_dump(mode="json") == REF["settings"]


def test_content_defaults_match_game_js():
    assert SiteContent().model_dump(mode="json") == REF["content"]


def test_rtp_of_defaults():
    assert rtp_of(GameSettings()).model_dump() == {"color": 0.931, "violet": 0.882, "number": 0.882}


async def test_public_settings(client):
    r = await client.get("/api/settings")
    assert r.status_code == 200
    body = r.json()
    assert (body["fee"], body["lockSec"], body["roundSec"], body["roundsPerDay"]) == (0.02, 30, 180, 480)
    assert body["rooms"]["sky"] == {"name": "Sky", "enabled": True}
    assert "alertBigWin" not in body and "alertBetsPerPeriod" not in body  # admin only
    assert all(type(body[k]) in (int, float) for k in ("fee", "minBet", "maxBet", "multColor", "dailyBonus"))


async def test_public_content(client):
    r = await client.get("/api/content")
    assert r.status_code == 200 and r.json() == REF["content"]


async def test_cache_is_filled_from_the_database(app):
    redis = get_redis()
    await redis.delete(SETTINGS_CACHE, CONTENT_CACHE)
    assert await get_game_settings() == GameSettings()
    assert json.loads(await redis.get(SETTINGS_CACHE))["fee"] == 0.02
    assert (await get_content()).banner_title == "ColorRush"
    assert json.loads(await redis.get(CONTENT_CACHE))["bannerTitle"] == "ColorRush"


def test_event_encoding_uses_numbers_and_epoch_ms():
    at = datetime(2026, 12, 10, tzinfo=UTC)
    payload = json.loads(events.encode({"type": "balance", "coins": Decimal("19.60"), "at": at}))
    assert payload == {"type": "balance", "coins": 19.6, "at": 1796860800000}
    with pytest.raises(ValueError):
        events.encode({"coins": 1})
