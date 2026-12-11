"""Shared helpers for admin routes, owned by Chat 1: paging, sorting, IST days, audit shortcut."""

from typing import Annotated, Any, Literal

from fastapi import Query
from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.schemas.common import ApiModel

IST_DAY = "(({col}) AT TIME ZONE 'Asia/Kolkata')::date"


def ist_date(col: Any) -> Any:
    """SQL expression: the IST calendar day of a timestamptz column."""
    return func.date(func.timezone("Asia/Kolkata", col))


class ListQuery(ApiModel):
    page: int = 1
    size: int = 25
    sort: str | None = None
    dir: Literal["asc", "desc"] = "desc"


def list_query(
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=500)] = 25,
    sort: Annotated[str | None, Query(max_length=40)] = None,
    dir: Annotated[Literal["asc", "desc"], Query()] = "desc",
) -> ListQuery:
    return ListQuery(page=page, size=size, sort=sort, dir=dir)


async def paginate(
    session: AsyncSession, stmt: Select, q: ListQuery, sortable: dict[str, Any], default: Any,
) -> tuple[list[Any], int]:
    """Server-side paging + sorting. `sortable` maps camelCase API names to columns/expressions."""
    total = await session.scalar(select(func.count()).select_from(stmt.order_by(None).subquery()))
    if q.sort is not None and q.sort not in sortable:
        raise AppError(f"Cannot sort by {q.sort}; use one of: {', '.join(sortable)}", code="VALIDATION_ERROR",
                       status=422)
    col = sortable[q.sort] if q.sort else default
    order = col.asc() if q.dir == "asc" else col.desc()
    rows = (await session.execute(stmt.order_by(order).limit(q.size).offset((q.page - 1) * q.size))).all()
    return list(rows), total or 0


def page_out(items: list[Any], total: int, q: ListQuery, **extra: Any) -> dict[str, Any]:
    return {"items": items, "total": total, "page": q.page, "size": q.size, **extra}
