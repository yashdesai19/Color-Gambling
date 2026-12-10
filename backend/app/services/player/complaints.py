"""Complaints and suggestions from players. Owned by Chat 2.

Players create complaints (status `wait`); Chat 1's admin side replies, completes and reopens them.
"""

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import ratelimit
from app.models import Complaint
from app.models.enums import ComplaintStatus
from app.schemas.common import Page, PageParams
from app.schemas.player.complaints import ComplaintIn, ComplaintOut

CREATE_LIMIT, CREATE_WINDOW_SEC = 5, 3600


async def create_complaint(session: AsyncSession, user_id: int, body: ComplaintIn) -> ComplaintOut:
    await ratelimit.hit(
        f"complaint:{user_id}", CREATE_LIMIT, CREATE_WINDOW_SEC, message="Too many complaints. Please try again later."
    )
    async with session.begin():
        row = Complaint(
            user_id=user_id, type=body.type, out_id=body.out_id, whatsapp=body.whatsapp,
            description=body.description, status=ComplaintStatus.wait,
        )
        session.add(row)
        await session.flush()
        await session.refresh(row)  # created_at and reply come from the database
        return ComplaintOut.model_validate(row)


async def list_complaints(
    session: AsyncSession, user_id: int, page: PageParams, status: ComplaintStatus | None = None
) -> Page[ComplaintOut]:
    where = [Complaint.user_id == user_id]
    if status is not None:
        where.append(Complaint.status == status)
    async with session.begin():
        total = await session.scalar(select(func.count()).select_from(Complaint).where(*where))
        rows = (
            await session.scalars(
                select(Complaint)
                .where(*where)
                .order_by(Complaint.created_at.desc(), Complaint.id.desc())
                .limit(page.size)
                .offset(page.offset)
            )
        ).all()
    return Page[ComplaintOut](
        items=[ComplaintOut.model_validate(r) for r in rows], total=total or 0, page=page.page, size=page.size
    )
