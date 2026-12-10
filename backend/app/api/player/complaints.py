"""Complaints and suggestions: GET/POST /api/complaints. Owned by Chat 2."""

from typing import Annotated

from fastapi import APIRouter, Query, status

from app.api.deps import CurrentUser, DbSession
from app.models.enums import ComplaintStatus
from app.schemas.common import Page, PageParams
from app.schemas.player.complaints import ComplaintIn, ComplaintOut
from app.services.player import complaints

router = APIRouter(tags=["player: complaints"])


@router.get("/complaints")
async def list_complaints(
    user: CurrentUser,
    session: DbSession,
    page: Annotated[PageParams, Query()],
    complaint_status: Annotated[ComplaintStatus | None, Query(alias="status")] = None,
) -> Page[ComplaintOut]:
    """My complaints, newest first; `?status=wait` or `?status=completed` to filter."""
    return await complaints.list_complaints(session, user.id, page, complaint_status)


@router.post("/complaints", status_code=status.HTTP_201_CREATED)
async def create_complaint(body: ComplaintIn, user: CurrentUser, session: DbSession) -> ComplaintOut:
    """At most 5 per hour per player."""
    return await complaints.create_complaint(session, user.id, body)
