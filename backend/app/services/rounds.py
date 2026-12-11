"""Round engine, owned by Chat 1: create rounds (with a committed seed), lock betting, settle, void, refund.

Every round of every room lives in `rounds` (unique room + period). The scheduler (services/scheduler.py) calls
`tick(now)`; everything also works by hand with an explicit `now` (tests, catch-up after downtime).

Settlement takes the round row FOR UPDATE, pays every pending bet with the fee and multipliers saved on the bet,
and reveals the seed, all in one transaction. Running it twice is harmless. Results come only from
fairness.result_for(); a forced result (dev_overrides) is read only when ENV=dev.
"""

import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.db import get_sessionmaker
from app.core.errors import AppError, Conflict, NotFound
from app.core.periods import RoundWindow, round_at
from app.models import Bet, DevOverride, Round
from app.models.enums import BetStatus, LedgerType, RoundStatus
from app.schemas.common import ApiModel, EpochMs
from app.services import events, fairness
from app.services.game import Multipliers, colors_of, payout_for
from app.services.ledger import move_coins
from app.services.settings import get_game_settings

log = logging.getLogger(__name__)
_LIVE = (RoundStatus.open, RoundStatus.locked)


# ---------------------------------------------------------------- public view

class RoundOut(ApiModel):
    """What players may see. `serverSeed` and `result` appear only once the round is over."""

    room: str
    period: str
    status: str
    starts_at: EpochMs
    ends_at: EpochMs
    lock_at: EpochMs
    seed_hash: str
    result: int | None = None
    colors: list[str] | None = None
    server_seed: str | None = None


def public_view(r: Round) -> RoundOut:
    over = r.status in (RoundStatus.settled, RoundStatus.void)
    settled = r.status is RoundStatus.settled
    return RoundOut(
        room=r.room, period=r.period, status=r.status.value, starts_at=r.starts_at, ends_at=r.ends_at,
        lock_at=r.lock_at, seed_hash=r.seed_hash,
        result=r.result if settled else None,
        colors=list(colors_of(r.result)) if settled and r.result is not None else None,
        server_seed=r.server_seed if over else None,
    )


def _round_new_event(r: Round) -> dict[str, Any]:
    return {"type": "round_new", "room": r.room, "period": r.period, "seedHash": r.seed_hash,
            "startsAt": r.starts_at, "endsAt": r.ends_at, "lockAt": r.lock_at}


# ---------------------------------------------------------------- create / read

async def ensure_round(session: AsyncSession, room: str, window: RoundWindow, lock_sec: int) -> tuple[Round, bool]:
    """The round of `room` in `window`, created with a fresh seed if missing. Returns (round, created)."""
    seed = fairness.new_seed()
    created_id = await session.scalar(
        pg_insert(Round).values(
            room=room, period=window.period, starts_at=window.starts_at, ends_at=window.ends_at,
            lock_at=window.lock_at(lock_sec), status=RoundStatus.open, seed_hash=fairness.seed_hash(seed),
            server_seed=seed,
        ).on_conflict_do_nothing(index_elements=[Round.room, Round.period]).returning(Round.id)
    )
    r = await session.scalar(select(Round).where(Round.room == room, Round.period == window.period))
    return r, created_id is not None


async def ensure_current_round(room: str, now: datetime | None = None) -> Round:
    """Current round of `room` (created if needed; publishes round_new when it is created). Own transaction."""
    now = now or datetime.now(UTC)
    rules = await get_game_settings()
    async with get_sessionmaker()() as session, session.begin():
        r, created = await ensure_round(session, room, round_at(now), rules.lock_sec)
    if created:
        await events.publish_room(room, _round_new_event(r))
    return r


async def current_round(session: AsyncSession, room: str, now: datetime | None = None) -> Round | None:
    """Read-only: the round of `room` running at `now`, if it exists yet."""
    period = round_at(now or datetime.now(UTC)).period
    return await session.scalar(select(Round).where(Round.room == room, Round.period == period))


# ---------------------------------------------------------------- dev-only override

async def set_dev_override(room: str, period: str, result: int | None) -> None:
    """TEST ONLY: force (or clear, with None) the result of a future/current round. Refused unless ENV=dev."""
    if not get_settings().is_dev:
        raise AppError("Forcing results is only possible in the dev environment", code="DEV_ONLY", status=403)
    if result is not None and not 0 <= result <= 9:
        raise AppError("A result is a digit 0-9", code="VALIDATION_ERROR", status=422)
    async with get_sessionmaker()() as session, session.begin():
        await session.execute(DevOverride.__table__.delete().where(
            DevOverride.room == room, DevOverride.period == period))
        if result is not None:
            session.add(DevOverride(room=room, period=period, result=result))


async def _forced_result(session: AsyncSession, r: Round) -> int | None:
    if not get_settings().is_dev:  # production never even reads the table
        return None
    return await session.scalar(
        select(DevOverride.result).where(DevOverride.room == r.room, DevOverride.period == r.period))


# ---------------------------------------------------------------- lock / settle

async def lock_due(now: datetime) -> list[Round]:
    """Mark open rounds whose betting time is over as locked (place_bet checks the time itself as well)."""
    async with get_sessionmaker()() as session, session.begin():
        locked = (await session.scalars(
            update(Round).where(Round.status == RoundStatus.open, Round.lock_at <= now)
            .values(status=RoundStatus.locked).returning(Round)
        )).all()
    for r in locked:
        await events.publish_room(r.room, {"type": "round_locked", "room": r.room, "period": r.period})
    return list(locked)


@dataclass
class Settlement:
    room: str
    period: str
    result: int
    forced: bool
    bets: int = 0
    winners: int = 0
    paid: Any = 0
    settled_bets: list[dict[str, Any]] = field(default_factory=list, repr=False)


async def settle_round(round_id: int, now: datetime) -> Settlement | None:
    """Settle one finished round in one transaction. None if it isn't finished or was already settled/voided."""
    async with get_sessionmaker()() as session, session.begin():
        r = await session.get(Round, round_id, with_for_update=True)
        if r is None or r.status not in _LIVE or r.ends_at > now:
            return None
        forced = await _forced_result(session, r)
        result = forced if forced is not None else fairness.result_for(r.server_seed, r.room, r.period)
        out = Settlement(room=r.room, period=r.period, result=result, forced=forced is not None)
        bets = (await session.scalars(
            select(Bet).where(Bet.round_id == r.id, Bet.status == BetStatus.pending)
            .order_by(Bet.user_id, Bet.id).with_for_update()
        )).all()
        ref = f"{r.room}:{r.period}"
        for bet in bets:  # ascending user_id: no deadlocks between wallets
            payout = payout_for(bet.selection, bet.amount, result, bet.fee_rate, Multipliers.from_json(bet.mult))
            bet.result, bet.payout, bet.settled_at = result, payout, now
            bet.status = BetStatus.won if payout > 0 else BetStatus.lost
            if payout > 0:
                await move_coins(session, bet.user_id, payout, LedgerType.payout, ref=ref)
                out.winners += 1
                out.paid += payout
            out.settled_bets.append({"userId": bet.user_id, "betId": bet.id, "status": bet.status.value,
                                     "payout": payout, "result": result})
        out.bets = len(bets)
        r.status, r.result, r.forced, r.settled_at = RoundStatus.settled, result, forced is not None, now
    await events.publish_room(out.room, {
        "type": "result", "room": out.room, "period": out.period, "result": result,
        "colors": list(colors_of(result)), "serverSeed": r.server_seed, "seedHash": r.seed_hash,
    })
    for b in out.settled_bets:
        await events.publish_user(b["userId"], {"type": "bet_settled", "betId": b["betId"], "room": out.room,
                                                "period": out.period, "status": b["status"], "payout": b["payout"],
                                                "result": b["result"]})
    return out


async def settle_due(now: datetime, limit: int = 50) -> list[Settlement]:
    """Settle every finished round (also old ones after downtime), oldest first."""
    async with get_sessionmaker()() as session:
        ids = (await session.scalars(
            select(Round.id).where(Round.status.in_(_LIVE), Round.ends_at <= now).order_by(Round.ends_at).limit(limit)
        )).all()
    done = []
    for round_id in ids:
        try:
            if (s := await settle_round(round_id, now)) is not None:
                done.append(s)
        except Exception:  # one broken round must not stop the others
            log.exception("settling round %s failed", round_id)
    return done


# ---------------------------------------------------------------- void / refund (admin, Step 8 routes)

async def _refund(session: AsyncSession, bet: Bet, reason: str, admin_id: int | None, now: datetime) -> None:
    bet.status, bet.void_reason, bet.settled_at = BetStatus.void, reason[:100], now
    await move_coins(session, bet.user_id, bet.amount, LedgerType.refund, ref=f"{bet.room}:{bet.period} {reason}"[:200],
                     admin_id=admin_id)


async def void_round(round_id: int, *, reason: str = "round voided", admin_id: int | None = None) -> int:
    """Cancel a round that isn't settled yet: every pending bet is refunded. Returns how many."""
    now = datetime.now(UTC)
    async with get_sessionmaker()() as session, session.begin():
        r = await session.get(Round, round_id, with_for_update=True)
        if r is None:
            raise NotFound("Round not found")
        if r.status not in _LIVE:
            raise Conflict(f"This round is already {r.status.value}")
        bets = (await session.scalars(
            select(Bet).where(Bet.round_id == r.id, Bet.status == BetStatus.pending)
            .order_by(Bet.user_id, Bet.id).with_for_update()
        )).all()
        for bet in bets:
            await _refund(session, bet, reason, admin_id, now)
        r.status, r.settled_at = RoundStatus.void, now
        refunded = [(b.user_id, b.id, b.amount) for b in bets]
    await events.publish_room(r.room, {"type": "round_void", "room": r.room, "period": r.period})
    for user_id, bet_id, amount in refunded:
        await events.publish_user(user_id, {"type": "bet_settled", "betId": bet_id, "room": r.room,
                                            "period": r.period, "status": "void", "payout": amount, "result": None})
    return len(refunded)


async def refund_bet(bet_id: int, *, reason: str = "admin refund", admin_id: int | None = None) -> Bet:
    """Refund one pending bet. Conflict if it was settled or refunded in the meantime."""
    now = datetime.now(UTC)
    async with get_sessionmaker()() as session, session.begin():
        bet = await session.get(Bet, bet_id, with_for_update=True)
        if bet is None:
            raise NotFound("Bet not found")
        if bet.status is not BetStatus.pending:
            raise Conflict(f"This bet is already {bet.status.value}")
        await _refund(session, bet, reason, admin_id, now)
    await events.publish_user(bet.user_id, {"type": "bet_settled", "betId": bet.id, "room": bet.room,
                                            "period": bet.period, "status": "void", "payout": bet.amount,
                                            "result": None})
    return bet

