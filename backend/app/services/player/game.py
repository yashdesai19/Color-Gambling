"""Bets, orders and round results as players see them. Owned by Chat 2.

Bets are created only through Chat 1's place_bet() (it checks the rules and debits the stake); settlement,
refunds and voids are Chat 1's too. Results come only from settled rounds, never from open ones.
"""

from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.periods import ROUNDS_PER_DAY, ist_day, parse_period
from app.models import Bet, Round
from app.models.enums import BetStatus, RoundStatus
from app.schemas.common import Page, PageParams
from app.schemas.player.game import BetOut, BetPlaced, ResultRow
from app.schemas.settings import ROOM_IDS
from app.services.bets import place_bet
from app.services.game import colors_of, selection_out
from app.services.ledger import get_balance
from app.services.rounds import RoundOut, ensure_current_round, public_view

_OVER = (RoundStatus.settled, RoundStatus.void)
_CENT = Decimal("0.01")


def bet_out(b: Bet, ends_at: datetime) -> BetOut:
    return BetOut(
        id=b.id, room=b.room, period=b.period, selection=selection_out(b.selection), amount=b.amount,
        fee=(b.amount * b.fee_rate).quantize(_CENT), status=b.status, result=b.result, payout=b.payout,
        ends_at=ends_at, created_at=b.created_at, settled_at=b.settled_at,
    )


async def bet(session: AsyncSession, user_id: int, room: str, selection: str | int, amount: Decimal,
              period: str | None) -> BetPlaced:
    placed = await place_bet(session, user_id, room, selection, amount, period)  # its own transaction
    async with session.begin():
        ends_at = await session.scalar(select(Round.ends_at).where(Round.id == placed.round_id))
        created = await session.get(Bet, placed.id)
        coins = await get_balance(session, user_id)
        return BetPlaced(bet=bet_out(created, ends_at), coins=coins)


async def list_bets(session: AsyncSession, user_id: int, page: PageParams,
                    status: BetStatus | None = None, room: str | None = None) -> Page[BetOut]:
    where = [Bet.user_id == user_id]
    if status is not None:
        where.append(Bet.status == status)
    if room is not None:
        where.append(Bet.room == room)
    async with session.begin():
        total = await session.scalar(select(func.count()).select_from(Bet).where(*where))
        rows = (await session.execute(
            select(Bet, Round.ends_at).join(Round, Round.id == Bet.round_id).where(*where)
            .order_by(Bet.created_at.desc(), Bet.id.desc()).limit(page.size).offset(page.offset)
        )).all()
    return Page[BetOut](items=[bet_out(b, e) for b, e in rows], total=total or 0, page=page.page, size=page.size)


async def current(room: str) -> RoundOut:
    return public_view(await ensure_current_round(room))


async def history(session: AsyncSession, room: str, page: PageParams) -> Page[RoundOut]:
    where = (Round.room == room, Round.status.in_(_OVER))
    async with session.begin():
        total = await session.scalar(select(func.count()).select_from(Round).where(*where))
        rows = (await session.scalars(
            select(Round).where(*where).order_by(Round.ends_at.desc()).limit(page.size).offset(page.offset)
        )).all()
    return Page[RoundOut](items=[public_view(r) for r in rows], total=total or 0, page=page.page, size=page.size)


async def trend(session: AsyncSession, room: str) -> list[ResultRow]:
    """Today's (IST) settled rounds of a room, oldest first: what the Trend page draws."""
    day = ist_day(datetime.now(UTC)).strftime("%Y%m%d")
    async with session.begin():
        rows = (await session.scalars(
            select(Round).where(Round.room == room, Round.status == RoundStatus.settled, Round.period.like(f"{day}%"))
            .order_by(Round.period).limit(ROUNDS_PER_DAY)
        )).all()
    return [_row(r) for r in rows]


async def search(session: AsyncSession, period: str) -> list[ResultRow]:
    """One period in every room. Only finished rounds; a running or future period is refused."""
    try:
        window = parse_period(period)
    except ValueError as exc:
        raise AppError(str(exc), code="VALIDATION_ERROR", status=422) from exc
    if window.ends_at > datetime.now(UTC):
        raise AppError("No result for this period yet", code="NOT_FINISHED", status=409)
    async with session.begin():
        rows = (await session.scalars(
            select(Round).where(Round.period == period, Round.status.in_(_OVER))
        )).all()
    found = {r.room: r for r in rows}
    return [_row(found[room]) for room in ROOM_IDS if room in found]


def _row(r: Round) -> ResultRow:
    settled = r.status is RoundStatus.settled
    return ResultRow(
        room=r.room, period=r.period, status=r.status.value, result=r.result if settled else None,
        colors=list(colors_of(r.result)) if settled and r.result is not None else None,
    )
