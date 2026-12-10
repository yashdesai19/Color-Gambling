"""Players I invited (registered with my invite code). Owned by Chat 2."""

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import User
from app.schemas.common import Page, PageParams
from app.schemas.player.invites import InviteOut


def mask_mobile(mobile: str) -> str:
    """9812345210 -> 98*****210: enough to recognise a friend, not enough to call them."""
    return f"{mobile[:2]}{'*' * max(len(mobile) - 5, 0)}{mobile[-3:]}" if len(mobile) > 5 else "*" * len(mobile)


async def list_invites(session: AsyncSession, user_id: int, page: PageParams) -> Page[InviteOut]:
    where = (User.invited_by_id == user_id, User.deleted_at.is_(None))
    async with session.begin():
        total = await session.scalar(select(func.count()).select_from(User).where(*where))
        rows = (
            await session.execute(
                select(User.id, User.mobile, User.created_at)
                .where(*where)
                .order_by(User.created_at.desc(), User.id.desc())
                .limit(page.size)
                .offset(page.offset)
            )
        ).all()
    return Page[InviteOut](
        items=[InviteOut(id=r.id, phone=mask_mobile(r.mobile), at=r.created_at) for r in rows],
        total=total or 0, page=page.page, size=page.size,
    )
