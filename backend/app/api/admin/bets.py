"""Admin > Bets: every bet with filters and totals; refund a pending bet."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import StringConstraints
from sqlalchemy import func, select

from app.api.admin.common import ListQuery, list_query, page_out, paginate
from app.api.admin.users import bet_row
from app.api.deps import Client, DbSession, require
from app.models import Admin, Bet, User
from app.models.enums import BetStatus
from app.permissions import Section
from app.schemas.common import ApiModel
from app.services import audit, rounds
from app.services.game import parse_selection

router = APIRouter(prefix="/bets", tags=["admin bets"])


@router.get("")
async def list_bets(
    _: Annotated[Admin, require(Section.bets)], session: DbSession, q: Annotated[ListQuery, Depends(list_query)],
    mobile: Annotated[str | None, Query(max_length=15)] = None, user_id: int | None = None,
    room: Annotated[str | None, Query(max_length=20)] = None,
    status: Literal["pending", "won", "lost", "void"] | None = None,
    period: Annotated[str | None, Query(max_length=11)] = None, pick: Annotated[str | None, Query(max_length=6)] = None,
):
    stmt = select(Bet, User.mobile).join(User, User.id == Bet.user_id)
    if mobile:
        stmt = stmt.where(User.mobile.contains(mobile))
    if user_id:
        stmt = stmt.where(Bet.user_id == user_id)
    if room:
        stmt = stmt.where(Bet.room == room)
    if status:
        stmt = stmt.where(Bet.status == BetStatus(status))
    if period:
        stmt = stmt.where(Bet.period.contains(period))
    if pick:
        stmt = stmt.where(Bet.selection == parse_selection(int(pick) if pick.isdigit() else pick))
    sums = stmt.with_only_columns(
        func.coalesce(func.sum(Bet.amount), 0), func.coalesce(func.sum(Bet.payout), 0),
        func.coalesce(func.sum(Bet.amount - Bet.payout).filter(Bet.status.in_([BetStatus.won, BetStatus.lost])), 0),
    )
    async with session.begin():
        rows, total = await paginate(session, stmt, q, {"createdAt": Bet.id, "amount": Bet.amount,
                                                         "payout": Bet.payout}, Bet.id)
        stake, paid, house = (await session.execute(sums)).one()
    return page_out([bet_row(b, m) for b, m in rows], total, q,
                    totals={"bets": total, "stake": stake, "payout": paid, "house": house})


class RefundIn(ApiModel):
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)] = "admin refund"


@router.post("/{bet_id}/refund")
async def refund(bet_id: int, admin: Annotated[Admin, require(Section.bets, write=True)], session: DbSession,
                 client: Client, body: RefundIn | None = None):
    reason = body.reason if body else "admin refund"
    bet = await rounds.refund_bet(bet_id, reason=reason, admin_id=admin.id)
    async with session.begin():
        audit.record(session, admin_id=admin.id, action=f"refund bet {bet.amount}", target=f"bet {bet_id}",
                     details={"user": bet.user_id, "round": f"{bet.room}:{bet.period}", "reason": reason}, ip=client.ip)
    return bet_row(bet)
