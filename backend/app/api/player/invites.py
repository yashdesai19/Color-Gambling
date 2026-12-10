"""Players who registered with my invite code: GET /api/invites. Owned by Chat 2."""

from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import CurrentUser, DbSession
from app.schemas.common import Page, PageParams
from app.schemas.player.invites import InviteOut
from app.services.player import invites

router = APIRouter(tags=["player: invites"])


@router.get("/invites")
async def list_invites(user: CurrentUser, session: DbSession, page: Annotated[PageParams, Query()]) -> Page[InviteOut]:
    """Newest first, phone numbers masked. `total` is the number of people invited."""
    return await invites.list_invites(session, user.id, page)
