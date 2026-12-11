"""Daily bonus, sign-in and luck draw. Owned by Chat 2. Coins move only through ledger.move_coins().

Each claim is decided by a row change in the same transaction as the coin move, so a double tap or two tabs
can never be paid twice:
- daily bonus: conditional UPDATE of users.last_bonus_at (only if 24 h have passed);
- sign-in: INSERT of today's sign_ins row (primary key user + IST day);
- luck draw: the player's row is locked while today's chances are counted and the draw is written.
"""

import secrets
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal

from sqlalchemy import func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import Conflict
from app.core.periods import IST, ist_day
from app.models import Bet, LuckDraw, SignIn, User
from app.models.enums import LedgerType
from app.schemas.player.rewards import (
    Credited,
    DrawRecord,
    LuckDrawState,
    RewardsOut,
    SignInOut,
    SignState,
    SpinOut,
)
from app.services.ledger import get_balance, move_coins
from app.services.settings import get_game_settings

BONUS_EVERY = timedelta(hours=24)
DRAW_RECORDS = 30


class AlreadyClaimed(Conflict):
    code, default_message = "ALREADY_CLAIMED", "Already claimed"


def _day_bounds(day: date) -> tuple[datetime, datetime]:
    start = datetime.combine(day, time(0), IST)
    return start, start + timedelta(days=1)


def draw_prize() -> int:
    """Same odds as the mock: 60% 5-24, 30% 25-99, 9% 100-299, 1% 500."""
    roll = secrets.randbelow(100)
    if roll < 60:
        return 5 + secrets.randbelow(20)
    if roll < 90:
        return 25 + secrets.randbelow(75)
    if roll < 99:
        return 100 + secrets.randbelow(200)
    return 500


# ---------------------------------------------------------------- daily bonus

async def claim_daily(session: AsyncSession, user_id: int) -> Credited:
    rules = await get_game_settings()
    async with session.begin():
        claimed = await session.scalar(
            update(User)
            .where(User.id == user_id, or_(User.last_bonus_at.is_(None), User.last_bonus_at <= func.now() - BONUS_EVERY))
            .values(last_bonus_at=func.now())
            .returning(User.id)
        )
        if claimed is None:
            last = await session.scalar(select(User.last_bonus_at).where(User.id == user_id))
            next_at = last + BONUS_EVERY
            hours = max(1, -(-int((next_at - datetime.now(UTC)).total_seconds()) // 3600))
            raise AlreadyClaimed(f"Next bonus in ~{hours}h", details={"nextAt": int(next_at.timestamp() * 1000)})
        amount = rules.daily_bonus
        coins = (
            await move_coins(session, user_id, amount, LedgerType.daily_bonus) if amount > 0
            else await get_balance(session, user_id)
        )
    return Credited(amount=amount, coins=coins)


# ---------------------------------------------------------------- sign-in

def sign_reward(streak: int, base: Decimal, step: Decimal, cap: Decimal) -> Decimal:
    return min(cap, base + streak * step)


async def sign_in(session: AsyncSession, user_id: int) -> SignInOut:
    rules = await get_game_settings()
    today = ist_day(datetime.now(UTC))
    async with session.begin():
        yesterday = await session.scalar(
            select(SignIn.streak_day).where(SignIn.user_id == user_id, SignIn.day == today - timedelta(days=1))
        )
        streak = (yesterday or 0) + 1
        reward = sign_reward(streak, rules.sign_base, rules.sign_step, rules.sign_max)
        inserted = await session.scalar(
            insert(SignIn)
            .values(user_id=user_id, day=today, streak_day=streak, reward=reward)
            .on_conflict_do_nothing()
            .returning(SignIn.day)
        )
        if inserted is None:
            raise AlreadyClaimed("Already signed in today")
        coins = (
            await move_coins(session, user_id, reward, LedgerType.sign_in, ref=f"day {streak}") if reward > 0
            else await get_balance(session, user_id)
        )
    return SignInOut(amount=reward, coins=coins, days=streak)


# ---------------------------------------------------------------- luck draw

async def _draw_chances(session: AsyncSession, user_id: int, today: date, free: int, per_bets: int) -> int:
    start, end = _day_bounds(today)
    bets = await session.scalar(
        select(func.count()).select_from(Bet).where(Bet.user_id == user_id, Bet.created_at >= start, Bet.created_at < end)
    )
    used = await session.scalar(
        select(func.count()).select_from(LuckDraw).where(LuckDraw.user_id == user_id, LuckDraw.day == today)
    )
    return max(0, free + (bets or 0) // max(1, per_bets) - (used or 0))


async def spin(session: AsyncSession, user_id: int) -> SpinOut:
    rules = await get_game_settings()
    today = ist_day(datetime.now(UTC))
    async with session.begin():
        await session.execute(select(User.id).where(User.id == user_id).with_for_update())  # one draw at a time
        if await _draw_chances(session, user_id, today, rules.free_draws, rules.draw_per_bets) <= 0:
            raise AlreadyClaimed("No draws left today")
        prize = Decimal(draw_prize())
        session.add(LuckDraw(user_id=user_id, day=today, prize=prize))
        coins = await move_coins(session, user_id, prize, LedgerType.luck_draw)
    return SpinOut(amount=prize, prize=prize, coins=coins)


# ---------------------------------------------------------------- summary

async def summary(session: AsyncSession, user_id: int) -> RewardsOut:
    rules = await get_game_settings()
    now = datetime.now(UTC)
    today = ist_day(now)
    async with session.begin():
        last_bonus = await session.scalar(select(User.last_bonus_at).where(User.id == user_id))
        latest = (
            await session.execute(
                select(SignIn.day, SignIn.streak_day, SignIn.reward, SignIn.created_at)
                .where(SignIn.user_id == user_id).order_by(SignIn.day.desc()).limit(1)
            )
        ).one_or_none()
        sign_total = await session.scalar(select(func.coalesce(func.sum(SignIn.reward), 0)).where(SignIn.user_id == user_id))
        chances = await _draw_chances(session, user_id, today, rules.free_draws, rules.draw_per_bets)
        draws = (
            await session.execute(
                select(LuckDraw.prize, LuckDraw.created_at).where(LuckDraw.user_id == user_id)
                .order_by(LuckDraw.id.desc()).limit(DRAW_RECORDS)
            )
        ).all()
        draw_total = await session.scalar(select(func.coalesce(func.sum(LuckDraw.prize), 0)).where(LuckDraw.user_id == user_id))

    next_bonus = last_bonus + BONUS_EVERY if last_bonus else None
    signed_today = latest is not None and latest.day == today
    streak_alive = latest is not None and latest.day >= today - timedelta(days=1)
    return RewardsOut(
        next_bonus_at=next_bonus if next_bonus and next_bonus > now else None,
        sign=SignState(
            days=latest.streak_day if streak_alive else 0,
            last=latest.created_at if latest else None,
            today=latest.reward if signed_today else Decimal(0),
            total=sign_total,
            signed_today=signed_today,
        ),
        luck_draw=LuckDrawState(
            chances=chances, total=draw_total, records=[DrawRecord(prize=p, at=at) for p, at in draws],
        ),
    )
