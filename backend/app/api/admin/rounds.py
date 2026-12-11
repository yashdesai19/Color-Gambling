"""Admin > Rounds: live bets + payout exposure per result, void a round, history. Forcing results: dev only."""

from collections import defaultdict
from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from pydantic import Field, StringConstraints
from sqlalchemy import func, select

from app.api.admin.common import ListQuery, list_query, page_out, paginate
from app.api.deps import Client, DbSession, require
from app.core.config import get_settings
from app.core.periods import round_at
from app.models import Admin, Bet, DevOverride, Round
from app.models.enums import BetStatus
from app.permissions import Section
from app.schemas.common import ApiModel
from app.services import audit, fairness, rounds
from app.services.game import Multipliers, payout_for
from app.services.settings import get_game_settings

router = APIRouter(prefix="/rounds", tags=["admin rounds"])
Reader = Annotated[Admin, require(Section.rounds)]
Writer = Annotated[Admin, require(Section.rounds, write=True)]
LABEL = {"teal": "Green", "amber": "Red", "indigo": "Violet"}


@router.get("/live")
async def live(_: Reader, session: DbSession):
    """Each room's current round: bets, stake per pick, and what we would pay for each possible result."""
    rules = await get_game_settings()
    dev = get_settings().is_dev
    now = datetime.now(UTC)
    out = []
    for room, cfg in rules.rooms.items():
        r = await rounds.ensure_current_round(room, now) if cfg.enabled else None
        async with session.begin():
            bets = (await session.scalars(select(Bet).where(Bet.round_id == r.id))).all() if r else []
            forced = await session.scalar(select(DevOverride.result).where(
                DevOverride.room == room, DevOverride.period == r.period)) if (r and dev) else None
        by_pick: dict[str, Decimal] = defaultdict(Decimal)
        for b in bets:
            by_pick[LABEL.get(b.selection, f"Number {b.selection}")] += b.amount
        pending = [b for b in bets if b.status is BetStatus.pending]
        exposure = [sum((payout_for(b.selection, b.amount, n, b.fee_rate, Multipliers.from_json(b.mult))
                         for b in pending), Decimal(0)) for n in range(10)]
        entry: dict[str, Any] = {
            "room": room, "name": cfg.name, "enabled": cfg.enabled, "roundId": r.id if r else None,
            "round": rounds.public_view(r).model_dump(mode="json") if r else None,
            "bets": len(bets), "pending": len(pending), "stake": sum((b.amount for b in bets), Decimal(0)),
            "byPick": dict(by_pick), "exposure": exposure,
        }
        if dev and r:  # test mode only: the natural result is a secret in production
            entry["naturalResult"] = fairness.result_for(r.server_seed, room, r.period)
            entry["forcedResult"] = forced
        out.append(entry)
    return out


class VoidIn(ApiModel):
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)] = "round voided"


@router.post("/{round_id}/void")
async def void(round_id: int, admin: Writer, session: DbSession, client: Client, body: VoidIn | None = None):
    reason = body.reason if body else "round voided"
    refunded = await rounds.void_round(round_id, reason=reason, admin_id=admin.id)
    async with session.begin():
        audit.record(session, admin_id=admin.id, action=f"void round, {refunded} bets refunded",
                     target=f"round {round_id}", details={"reason": reason}, ip=client.ip)
    return {"refunded": refunded}


@router.get("/history")
async def history(
    _: Reader, session: DbSession, q: Annotated[ListQuery, Depends(list_query)],
    room: Annotated[str, Query(max_length=20)] = "sky",
):
    s = select(Bet.round_id, func.count().label("bets"), func.sum(Bet.amount).label("stake"),
               func.sum(Bet.payout).label("paid")).group_by(Bet.round_id).subquery()
    stmt = (select(Round, func.coalesce(s.c.bets, 0), func.coalesce(s.c.stake, 0), func.coalesce(s.c.paid, 0))
            .outerjoin(s, s.c.round_id == Round.id).where(Round.room == room))
    async with session.begin():
        rows, total = await paginate(session, stmt, q, {"period": Round.period}, Round.id)
    return page_out([{
        **rounds.public_view(r).model_dump(mode="json"), "id": r.id, "forced": r.forced, "bets": n,
        "stake": stake, "payout": paid, "house": stake - paid,
    } for r, n, stake, paid in rows], total, q)


# ---------------------------------------------------------------- dev only (route not registered elsewhere)

dev_router = APIRouter(prefix="/rounds", tags=["admin rounds (dev only)"])


class OverrideIn(ApiModel):
    room: Annotated[str, StringConstraints(max_length=20)]
    period: Annotated[str, StringConstraints(max_length=11)] | None = None  # default: the current period
    result: Annotated[int, Field(ge=0, le=9)] | None = None  # None clears


@dev_router.put("/override")
async def override(body: OverrideIn, admin: Writer, session: DbSession, client: Client):
    """TEST ONLY: force the result of a round. This route exists only when ENV=dev."""
    period = body.period or round_at(datetime.now(UTC)).period
    await rounds.set_dev_override(body.room, period, body.result)
    async with session.begin():
        audit.record(session, admin_id=admin.id, action=f"force result {body.result}", target=f"{body.room}:{period}",
                     ip=client.ip)
    return {"room": body.room, "period": period, "result": body.result}
