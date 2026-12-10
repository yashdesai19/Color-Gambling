"""Game settings and site content: stored in the DB, cached in Redis. Owned by Chat 1.

    settings = await get_game_settings()   # GameSettings: game.js defaults + whatever admins saved
    content = await get_content()          # SiteContent

Both read Redis first and fall back to the database with their own short session, so they are safe to call
anywhere, before or inside your own transaction. Admins change them with update_settings / update_content:
only changed keys are stored, the cache is written through, and settings_changed / content_changed is published.
"""

import copy
import json
import logging
from decimal import Decimal
from typing import Any

from pydantic import ValidationError
from redis.exceptions import RedisError
from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_sessionmaker
from app.core.errors import AppError, invalid
from app.core.redis import get_redis
from app.models import ContentRow, SettingRow
from app.schemas.settings import GameSettings, Rtp, SiteContent
from app.services import audit, events

log = logging.getLogger(__name__)

SETTINGS_CACHE = "cache:settings:v1"
CONTENT_CACHE = "cache:content:v1"
CACHE_TTL_SEC = 300
_SETTINGS_LOCK, _CONTENT_LOCK = 4_101_001, 4_101_002  # advisory locks: one admin save at a time

DEFAULT_SETTINGS: dict[str, Any] = GameSettings().model_dump(mode="json")
DEFAULT_CONTENT: dict[str, Any] = SiteContent().model_dump(mode="json")


# ---------------------------------------------------------------- cache

async def _cache_get(key: str) -> dict[str, Any] | None:
    try:
        raw = await get_redis().get(key)
    except (RedisError, OSError):
        log.warning("redis unavailable: reading %s from the database", key)
        return None
    return json.loads(raw) if raw else None


async def _cache_put(key: str, data: dict[str, Any], *, only_if_missing: bool) -> None:
    # Readers fill the cache only if it is empty (NX); a save overwrites it. A reader holding values from before a
    # save can therefore never replace what the save wrote.
    try:
        await get_redis().set(key, json.dumps(data), ex=CACHE_TTL_SEC, nx=only_if_missing)
    except (RedisError, OSError):
        log.warning("redis unavailable: %s not cached", key)


async def _stored(model: type[SettingRow] | type[ContentRow]) -> dict[str, Any]:
    async with get_sessionmaker()() as session, session.begin():
        return dict((await session.execute(select(model.key, model.value))).all())


# ---------------------------------------------------------------- merge

def _merge_settings(base: dict[str, Any], changes: dict[str, Any]) -> dict[str, Any]:
    """`changes` over `base`; rooms merge room by room and field by field. Unknown keys are kept for validation."""
    merged = copy.deepcopy(base)
    for key, value in changes.items():
        if key == "rooms" and isinstance(value, dict):
            for room_id, room in value.items():
                current = merged["rooms"].get(room_id)
                merged["rooms"][room_id] = {**current, **room} if isinstance(current, dict) and isinstance(room, dict) else room
        else:
            merged[key] = value
    return merged


def _known(stored: dict[str, Any], defaults: dict[str, Any]) -> dict[str, Any]:
    """Drop keys this version doesn't know (left over from older versions)."""
    known = {k: v for k, v in stored.items() if k in defaults}
    if isinstance(known.get("rooms"), dict):
        known["rooms"] = {r: v for r, v in known["rooms"].items() if r in defaults["rooms"]}
    return known


# ---------------------------------------------------------------- read

async def get_game_settings() -> GameSettings:
    data = await _cache_get(SETTINGS_CACHE)
    if data is None:
        merged = _merge_settings(DEFAULT_SETTINGS, _known(await _stored(SettingRow), DEFAULT_SETTINGS))
        data = GameSettings.model_validate(merged).model_dump(mode="json")
        await _cache_put(SETTINGS_CACHE, data, only_if_missing=True)
    return GameSettings.model_validate(data)


async def get_content() -> SiteContent:
    data = await _cache_get(CONTENT_CACHE)
    if data is None:
        data = {**DEFAULT_CONTENT, **_known(await _stored(ContentRow), DEFAULT_CONTENT)}
        await _cache_put(CONTENT_CACHE, data, only_if_missing=True)
    return SiteContent.model_validate(data)


def rtp_of(s: GameSettings) -> Rtp:
    """Same formula as the admin panel: 4 of 10 digits pay multColor, 1 pays multColorHalf, and so on."""
    keep = 1 - s.fee
    return Rtp(
        color=float((4 * s.mult_color + s.mult_color_half) / 10 * keep),
        violet=float(Decimal("0.2") * s.mult_violet * keep),
        number=float(Decimal("0.1") * s.mult_number * keep),
    )


# ---------------------------------------------------------------- write (admins)

def _reject_unknown(patch: dict[str, Any], defaults: dict[str, Any], what: str) -> None:
    unknown = sorted(set(patch) - set(defaults))
    if unknown:
        raise AppError(f"Unknown {what}: {unknown[0]}", code="VALIDATION_ERROR", status=422)


async def _upsert(session: AsyncSession, model: type[SettingRow] | type[ContentRow], key: str, value: Any,
                  admin_id: int) -> None:
    stmt = pg_insert(model).values(key=key, value=value, updated_by=admin_id)
    await session.execute(stmt.on_conflict_do_update(
        index_elements=[model.key],
        set_={"value": stmt.excluded.value, "updated_by": stmt.excluded.updated_by, "updated_at": func.now()},
    ))


async def update_settings(session: AsyncSession, patch: dict[str, Any], *, admin_id: int, ip: str = "") -> GameSettings:
    """Save the keys in `patch` (camelCase, rooms may be partial). Invalid input -> 422, nothing saved."""
    _reject_unknown(patch, DEFAULT_SETTINGS, "setting")
    async with session.begin():
        await session.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": _SETTINGS_LOCK})
        stored = dict((await session.execute(select(SettingRow.key, SettingRow.value))).all())
        current = GameSettings.model_validate(
            _merge_settings(DEFAULT_SETTINGS, _known(stored, DEFAULT_SETTINGS))
        ).model_dump(mode="json")
        try:
            new = GameSettings.model_validate(_merge_settings(current, patch))
        except ValidationError as exc:
            raise invalid(exc) from exc
        new_json = new.model_dump(mode="json")
        changed = {k: [current[k], new_json[k]] for k in new_json if new_json[k] != current[k]}
        for key in changed:
            await _upsert(session, SettingRow, key, new_json[key], admin_id)
        if changed:
            audit.record(session, admin_id=admin_id, action="settings saved", target=", ".join(changed),
                         details={"changed": changed}, ip=ip)
    await _cache_put(SETTINGS_CACHE, new_json, only_if_missing=False)
    if changed:
        await events.publish_all({"type": "settings_changed"})
    return new


async def update_content(session: AsyncSession, patch: dict[str, Any], *, admin_id: int, ip: str = "") -> SiteContent:
    _reject_unknown(patch, DEFAULT_CONTENT, "content field")
    async with session.begin():
        await session.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": _CONTENT_LOCK})
        stored = dict((await session.execute(select(ContentRow.key, ContentRow.value))).all())
        current = {**DEFAULT_CONTENT, **_known(stored, DEFAULT_CONTENT)}
        try:
            new = SiteContent.model_validate({**current, **patch})
        except ValidationError as exc:
            raise invalid(exc) from exc
        new_json = new.model_dump(mode="json")
        changed = [k for k in new_json if new_json[k] != current[k]]
        for key in changed:
            await _upsert(session, ContentRow, key, new_json[key], admin_id)
        if changed:
            audit.record(session, admin_id=admin_id, action="content saved", target=", ".join(changed),
                         details={"changed": changed}, ip=ip)
    await _cache_put(CONTENT_CACHE, new_json, only_if_missing=False)
    if changed:
        await events.publish_all({"type": "content_changed"})
    return new
