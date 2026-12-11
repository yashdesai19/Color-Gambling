"""Placing a bet, owned by Chat 1. Chat 2's POST /api/bets calls place_bet().

    bet = await place_bet(session, user.id, "sky", "teal", Decimal("100"), period="20261210001")

place_bet runs its own transaction on `session` (pass a session that isn't in a transaction). It checks maintenance,
room, limits and the lock window under a share lock on the round (so settlement can't start meanwhile), saves the
bet with the current fee and multipliers, and takes the stake through the ledger. Not enough coins -> nothing saved.
"""

from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, Conflict
from app.core.periods import round_at
from app.models import Bet, Round
from app.models.enums import BetStatus, LedgerType, RoundStatus
from app.services import events
from app.services.game import Multipliers, parse_selection
from app.services.ledger import move_coins
from app.services.rounds import _round_new_event, ensure_round
from app.services.settings import get_game_settings

_CENT = Decimal("0.01")


class Maintenance(AppError):
    status, code, default_message = 503, "MAINTENANCE", "The game is under maintenance"


class RoomClosed(Conflict):
    code, default_message = "ROOM_CLOSED", "This room is closed"


class BettingLocked(Conflict):
    code, default_message = "BETTING_LOCKED", "Betting for this round is closed"


class BetLimit(AppError):
    code, default_message = "BET_LIMIT", "Bet amount is outside the limits"


async def place_bet(
    session: AsyncSession, user_id: int, room: str, selection: str | int, amount: Decimal | int,
    period: str | None = None, *, now: datetime | None = None,
) -> Bet:
    rules = await get_game_settings()
    pick = parse_selection(selection)
    if isinstance(amount, float) or not isinstance(amount, Decimal | int):
        raise BetLimit("Amount must be a number with at most 2 decimals")
    stake = Decimal(amount)
    if stake != stake.quantize(_CENT) or stake <= 0:
        raise BetLimit("Amount must be positive with at most 2 decimals")
    if rules.maintenance:
        raise Maintenance()
    if room not in rules.rooms or not rules.rooms[room].enabled:
        raise RoomClosed()
    if stake < rules.min_bet:
        raise BetLimit(f"Minimum order is {rules.min_bet.normalize():f}")
    if stake > rules.max_bet:
        raise BetLimit(f"Maximum order is {rules.max_bet.normalize():f}")
    now = now or datetime.now(UTC)
    window = round_at(now)
    if period is not None and period != window.period:
        raise BettingLocked("This round is over, please pick the current one")

    async with session.begin():
        r, created = await ensure_round(session, room, window, rules.lock_sec)
        r = await session.scalar(select(Round).where(Round.id == r.id).with_for_update(read=True))
        if r.status is not RoundStatus.open or now >= r.lock_at:
            raise BettingLocked()
        bet = Bet(
            user_id=user_id, round_id=r.id, room=room, period=r.period, selection=pick, amount=stake,
            fee_rate=rules.fee, mult=Multipliers.from_settings(rules).to_json(), status=BetStatus.pending,
        )
        session.add(bet)
        await session.flush()
        await move_coins(session, user_id, -stake, LedgerType.bet, ref=f"{room}:{r.period}")
    if created:
        await events.publish_room(room, _round_new_event(r))
    return bet
