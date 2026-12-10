"""Admin settings and content (CMS), owned by Chat 1. Settings: super admins. Content: super + manager."""

from typing import Annotated, Any

from fastapi import APIRouter, Body

from app.api.deps import Client, DbSession, require
from app.models import Admin
from app.permissions import Section
from app.schemas.settings import AdminContentOut, AdminSettingsOut, GameSettings, SiteContent
from app.services.settings import get_content, get_game_settings, rtp_of, update_content, update_settings

router = APIRouter(tags=["admin settings"])

SETTINGS_EXAMPLE = {"fee": 0.03, "rooms": {"nova": {"enabled": False}}}
CONTENT_EXAMPLE = {"welcomeTitle": "Welcome back!"}


def _settings_out(s: GameSettings) -> AdminSettingsOut:
    return AdminSettingsOut(settings=s, defaults=GameSettings(), rtp=rtp_of(s))


@router.get("/settings", dependencies=[require(Section.settings)])
async def read_settings() -> AdminSettingsOut:
    return _settings_out(await get_game_settings())


@router.put("/settings")
async def save_settings(
    patch: Annotated[dict[str, Any], Body(examples=[SETTINGS_EXAMPLE])],
    admin: Annotated[Admin, require(Section.settings, write=True)],
    session: DbSession,
    client: Client,
) -> AdminSettingsOut:
    """Send only what changes (rooms may be partial); everything else keeps its value. Invalid input -> 422."""
    return _settings_out(await update_settings(session, patch, admin_id=admin.id, ip=client.ip))


@router.get("/content", dependencies=[require(Section.content)])
async def read_content() -> AdminContentOut:
    return AdminContentOut(content=await get_content(), defaults=SiteContent())


@router.put("/content")
async def save_content(
    patch: Annotated[dict[str, Any], Body(examples=[CONTENT_EXAMPLE])],
    admin: Annotated[Admin, require(Section.content, write=True)],
    session: DbSession,
    client: Client,
) -> AdminContentOut:
    content = await update_content(session, patch, admin_id=admin.id, ip=client.ip)
    return AdminContentOut(content=content, defaults=SiteContent())
