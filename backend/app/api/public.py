"""Public game rules and site texts (no login needed), owned by Chat 1."""

from fastapi import APIRouter

from app.schemas.settings import ADMIN_ONLY_SETTINGS, PublicSettings, SiteContent
from app.services.settings import get_content, get_game_settings

router = APIRouter(prefix="/api", tags=["public"])


@router.get("/settings")
async def settings() -> PublicSettings:
    """Fee, lock time, bet limits, multipliers, rewards, VIP levels, rooms, maintenance, round length."""
    current = await get_game_settings()
    return PublicSettings.model_validate(current.model_dump(exclude=ADMIN_ONLY_SETTINGS))


@router.get("/content")
async def content() -> SiteContent:
    return await get_content()
