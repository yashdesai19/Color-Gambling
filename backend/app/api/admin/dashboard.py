"""Admin > Dashboard: totals, last 7 days, rooms today, top players, recent activity (IST days)."""

from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter
from sqlalchemy import case, func, select

from app.api.admin.common import ist_date
from app.api.admin.users import ms
from app.api.deps import DbSession, require
from app.core.periods import ist_day
from app.models import Admin, Bet, LedgerEntry, User, Wallet
from app.models.enums import BetStatus, LedgerType
from app.permissions import Section

router = APIRouter(tags=["admin dashboard"])
ISSUED = [LedgerType.register_bonus, LedgerType.daily_bonus, LedgerType.sign_in, LedgerType.invite_bonus,
          LedgerType.luck_draw, LedgerType.admin_adjust, LedgerType.gift_code]


@router.get("/dashboard")
async def dashboard(_: Annotated[Admin, require(Section.dashboard)], session: DbSession):
    today = ist_day(datetime.now(UTC))
    week = [today - timedelta(days=6 - i) for i in range(7)]
    settled = Bet.status.in_([BetStatus.won, BetStatus.lost])
    day = ist_date(Bet.created_at)
    async with session.begin():
        users = await session.scalar(select(func.count()).select_from(User).where(User.deleted_at.is_(None)))
        new_today = await session.scalar(select(func.count()).select_from(User).where(ist_date(User.created_at) == today))
        coins = await session.scalar(select(func.coalesce(func.sum(Wallet.balance), 0)))
        issued = await session.scalar(select(func.coalesce(func.sum(LedgerEntry.delta), 0))
                                      .where(LedgerEntry.type.in_(ISSUED)))
        pending = await session.scalar(select(func.count()).select_from(Bet).where(Bet.status == BetStatus.pending))
        daily = {d: (n, stake, paid, players, house) for d, n, stake, paid, players, house in (await session.execute(
            select(day, func.count(), func.sum(Bet.amount), func.sum(Bet.payout), func.count(func.distinct(Bet.user_id)),
                   func.coalesce(func.sum(case((settled, Bet.amount - Bet.payout), else_=0)), 0))
            .where(day >= week[0], Bet.status != BetStatus.void).group_by(day)
        )).all()}
        rooms = (await session.execute(
            select(Bet.room, func.count(), func.sum(Bet.amount), func.sum(Bet.payout),
                   func.coalesce(func.sum(case((settled, Bet.amount - Bet.payout), else_=0)), 0))
            .where(day == today, Bet.status != BetStatus.void).group_by(Bet.room)
        )).all()
        net = func.coalesce(func.sum(case((settled, Bet.payout - Bet.amount), else_=0)), 0)
        top = (await session.execute(
            select(User.id, User.mobile, func.count(Bet.id), func.sum(Bet.amount), net, Wallet.balance)
            .join(Bet, Bet.user_id == User.id).join(Wallet, Wallet.user_id == User.id)
            .group_by(User.id, Wallet.balance).order_by(net.desc()).limit(10)
        )).all()
        recent = (await session.execute(
            select(LedgerEntry, User.mobile).join(User, User.id == LedgerEntry.user_id)
            .order_by(LedgerEntry.id.desc()).limit(50)
        )).all()
    t = daily.get(today, (0, 0, 0, 0, 0))
    return {
        "users": users, "newToday": new_today, "activeToday": t[3], "coinsInCirculation": coins, "coinsIssued": issued,
        "betsToday": t[0], "pending": pending, "stakedToday": t[1] or 0, "paidToday": t[2] or 0, "houseToday": t[4],
        "last7Days": [{"day": d.isoformat(), "bets": daily.get(d, (0,))[0], "stake": (daily.get(d) or (0, 0))[1] or 0,
                       "payout": (daily.get(d) or (0, 0, 0))[2] or 0, "players": (daily.get(d) or (0, 0, 0, 0))[3]}
                      for d in week],
        "roomsToday": [{"room": r, "bets": n, "stake": s, "payout": p, "house": h} for r, n, s, p, h in rooms],
        "topPlayers": [{"id": i, "mobile": m, "bets": n, "staked": s, "net": nt, "coins": c} for i, m, n, s, nt, c in top],
        "recent": [{"at": ms(e.created_at), "userId": e.user_id, "mobile": m, "type": e.type.value, "delta": e.delta}
                   for e, m in recent],
    }
