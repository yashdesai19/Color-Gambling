"""Messages and notices as players see them. Owned by Chat 2.

Chat 1 (admin) creates messages and notices; players only read them and mark them read / seen
(insert-only, ON CONFLICT DO NOTHING, so repeating a call is harmless).
"""

from sqlalchemy import ColumnElement, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFound
from app.models import Message, MessageRead, MessageRecipient, Notice, NoticeSeen
from app.models.enums import Audience
from app.schemas.common import PageParams
from app.schemas.player.inbox import MessageOut, MessagePage, NoticeOut

NOTICES_MAX = 50


def _visible_to(user_id: int) -> ColumnElement[bool]:
    """Messages to everyone, or to a list that includes this player."""
    to_me = select(MessageRecipient.user_id).where(
        MessageRecipient.message_id == Message.id, MessageRecipient.user_id == user_id
    )
    return or_(Message.audience == Audience.all, to_me.exists())


def _read_by(user_id: int) -> ColumnElement[bool]:
    return (
        select(MessageRead.user_id)
        .where(MessageRead.message_id == Message.id, MessageRead.user_id == user_id)
        .exists()
    )


async def list_messages(session: AsyncSession, user_id: int, page: PageParams) -> MessagePage:
    visible, read = _visible_to(user_id), _read_by(user_id)
    async with session.begin():
        total = await session.scalar(select(func.count()).select_from(Message).where(visible))
        unread = await session.scalar(select(func.count()).select_from(Message).where(visible, ~read))
        rows = (
            await session.execute(
                select(Message.id, Message.title, Message.body, Message.created_at, read.label("read"))
                .where(visible)
                .order_by(Message.created_at.desc(), Message.id.desc())
                .limit(page.size)
                .offset(page.offset)
            )
        ).all()
    items = [MessageOut(id=r.id, title=r.title, body=r.body, at=r.created_at, read=r.read) for r in rows]
    return MessagePage(items=items, total=total or 0, page=page.page, size=page.size, unread=unread or 0)


async def mark_read(session: AsyncSession, user_id: int, message_id: int) -> None:
    async with session.begin():
        found = await session.scalar(select(Message.id).where(Message.id == message_id, _visible_to(user_id)))
        if found is None:
            raise NotFound("Message not found")
        await session.execute(
            insert(MessageRead).values(message_id=message_id, user_id=user_id).on_conflict_do_nothing()
        )


def _active_now() -> ColumnElement[bool]:
    now = func.now()
    return (
        Notice.active.is_(True)
        & or_(Notice.start_at.is_(None), Notice.start_at <= now)
        & or_(Notice.end_at.is_(None), Notice.end_at >= now)
    )


async def list_notices(session: AsyncSession, user_id: int) -> list[NoticeOut]:
    """Notices active right now, newest first, each with this player's `seen` flag."""
    seen = (
        select(NoticeSeen.user_id).where(NoticeSeen.notice_id == Notice.id, NoticeSeen.user_id == user_id).exists()
    )
    async with session.begin():
        rows = (
            await session.execute(
                select(Notice.id, Notice.type, Notice.title, Notice.body, Notice.created_at, seen.label("seen"))
                .where(_active_now())
                .order_by(Notice.created_at.desc(), Notice.id.desc())
                .limit(NOTICES_MAX)
            )
        ).all()
    return [NoticeOut(id=r.id, type=r.type, title=r.title, body=r.body, at=r.created_at, seen=r.seen) for r in rows]


async def mark_seen(session: AsyncSession, user_id: int, notice_id: int) -> None:
    async with session.begin():
        if await session.scalar(select(Notice.id).where(Notice.id == notice_id)) is None:
            raise NotFound("Notice not found")
        await session.execute(insert(NoticeSeen).values(notice_id=notice_id, user_id=user_id).on_conflict_do_nothing())
