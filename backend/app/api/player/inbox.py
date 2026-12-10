"""Messages (inbox) and notices (bell + popup) for the logged-in player. Owned by Chat 2."""

from typing import Annotated

from fastapi import APIRouter, Path, Query, status

from app.api.deps import CurrentUser, DbSession
from app.schemas.common import PageParams
from app.schemas.player.inbox import MessagePage, NoticeOut
from app.services.player import inbox

router = APIRouter(tags=["player: inbox"])

Id = Annotated[int, Path(ge=1, le=2**63 - 1)]


@router.get("/messages")
async def list_messages(user: CurrentUser, session: DbSession, page: Annotated[PageParams, Query()]) -> MessagePage:
    """Newest first. `unread` counts every unread message, not only this page."""
    return await inbox.list_messages(session, user.id, page)


@router.post("/messages/{message_id}/read", status_code=status.HTTP_204_NO_CONTENT)
async def read_message(message_id: Id, user: CurrentUser, session: DbSession) -> None:
    await inbox.mark_read(session, user.id, message_id)


@router.get("/notices")
async def list_notices(user: CurrentUser, session: DbSession) -> list[NoticeOut]:
    """Notices active now (at most 50), newest first. Show each unseen popup once, then mark it seen."""
    return await inbox.list_notices(session, user.id)


@router.post("/notices/{notice_id}/seen", status_code=status.HTTP_204_NO_CONTENT)
async def see_notice(notice_id: Id, user: CurrentUser, session: DbSession) -> None:
    await inbox.mark_seen(session, user.id, notice_id)
