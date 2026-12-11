"""Admin 8b: Ledger (+CSV), Reports, Alerts, Gift codes, Red envelopes, Referrals, Luck draw. Owned by Chat 1."""

import csv
import io
import secrets
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from pydantic import Field, StringConstraints
from sqlalchemy import case, func, select, update

from app.api.admin.common import ListQuery, ist_date, list_query, page_out, paginate
from app.api.admin.users import ms
from app.api.deps import Client, DbSession, require
from app.core.errors import Conflict, NotFound
from app.core.periods import ist_day
from app.models import (
    Admin,
    Bet,
    Envelope,
    GiftCode,
    GiftRedemption,
    LedgerEntry,
    LuckDraw,
    User,
)
from app.models.enums import BetStatus, EnvelopeStatus, LedgerType
from app.permissions import Section
from app.schemas.common import ApiModel, from_ms
from app.services import audit
from app.services.game import selection_out
from app.services.ledger import move_coins, reconcile
from app.services.settings import get_game_settings

router = APIRouter(tags=["admin money"])
BONUS = [LedgerType.register_bonus, LedgerType.daily_bonus, LedgerType.sign_in, LedgerType.invite_bonus,
         LedgerType.luck_draw, LedgerType.gift_code]


# ---------------------------------------------------------------- ledger

def _ledger_stmt(mobile, user_id, kind, day):
    stmt = select(LedgerEntry, User.mobile).join(User, User.id == LedgerEntry.user_id)
    if mobile:
        stmt = stmt.where(User.mobile.contains(mobile))
    if user_id:
        stmt = stmt.where(LedgerEntry.user_id == user_id)
    if kind:
        stmt = stmt.where(LedgerEntry.type == LedgerType(kind))
    if day:
        stmt = stmt.where(ist_date(LedgerEntry.created_at) == day)
    return stmt


def _row(e: LedgerEntry, mobile: str) -> dict:
    return {"id": e.id, "at": ms(e.created_at), "userId": e.user_id, "mobile": mobile, "type": e.type.value,
            "delta": e.delta, "balance": e.balance_after, "ref": e.ref, "adminId": e.admin_id}


Kind = Literal[tuple(t.value for t in LedgerType)]  # type: ignore[valid-type]


@router.get("/ledger")
async def ledger(_: Annotated[Admin, require(Section.ledger)], session: DbSession,
                 q: Annotated[ListQuery, Depends(list_query)], mobile: Annotated[str | None, Query(max_length=15)] = None,
                 user_id: int | None = None, type: Kind | None = None, day: date | None = None):
    stmt = _ledger_stmt(mobile, user_id, type, day)
    sub = stmt.subquery()
    async with session.begin():
        rows, total = await paginate(session, stmt, q, {"at": LedgerEntry.id, "delta": LedgerEntry.delta}, LedgerEntry.id)
        by_type = dict((await session.execute(select(sub.c.type, func.sum(sub.c.delta)).group_by(sub.c.type))).all())
    return page_out([_row(e, m) for e, m in rows], total, q,
                    byType={k.value: v for k, v in by_type.items()}, net=sum(by_type.values(), Decimal(0)))


@router.get("/ledger/export.csv")
async def ledger_csv(_: Annotated[Admin, require(Section.ledger)], session: DbSession,
                     mobile: Annotated[str | None, Query(max_length=15)] = None, user_id: int | None = None,
                     type: Kind | None = None, day: date | None = None):
    async with session.begin():
        rows = (await session.execute(_ledger_stmt(mobile, user_id, type, day)
                                      .order_by(LedgerEntry.id.desc()).limit(100_000))).all()
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["id", "time_utc", "user_id", "mobile", "type", "delta", "balance", "ref"])
    for e, m in rows:
        w.writerow([e.id, e.created_at.astimezone(UTC).isoformat(), e.user_id, m, e.type.value, e.delta,
                    e.balance_after, e.ref])
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": "attachment; filename=ledger.csv"})


# ---------------------------------------------------------------- reports

@router.get("/reports/daily")
async def daily_report(_: Annotated[Admin, require(Section.reports)], session: DbSession,
                       days: Annotated[int, Query(ge=1, le=366)] = 30):
    today = ist_day(datetime.now(UTC))
    first = today - timedelta(days=days - 1)
    bday, lday, uday = ist_date(Bet.created_at), ist_date(LedgerEntry.created_at), ist_date(User.created_at)
    settled = Bet.status.in_([BetStatus.won, BetStatus.lost])
    async with session.begin():
        bets = {d: r for d, *r in (await session.execute(
            select(bday, func.count(func.distinct(Bet.user_id)), func.count(), func.sum(Bet.amount),
                   func.sum(Bet.payout), func.coalesce(func.sum(case((settled, Bet.amount - Bet.payout), else_=0)), 0))
            .where(bday >= first, Bet.status != BetStatus.void).group_by(bday))).all()}
        led = {d: r for d, *r in (await session.execute(
            select(lday, func.coalesce(func.sum(LedgerEntry.delta).filter(LedgerEntry.type.in_(BONUS)), 0),
                   func.coalesce(func.sum(LedgerEntry.delta).filter(LedgerEntry.type == LedgerType.admin_adjust), 0),
                   func.coalesce(func.sum(LedgerEntry.delta).filter(LedgerEntry.type == LedgerType.refund), 0))
            .where(lday >= first).group_by(lday))).all()}
        new = dict((await session.execute(select(uday, func.count()).where(uday >= first).group_by(uday))).all())
    out = []
    for i in range(days):
        d = today - timedelta(days=i)
        b, lg = bets.get(d, [0, 0, 0, 0, 0]), led.get(d, [0, 0, 0])
        out.append({"day": d.isoformat(), "newUsers": new.get(d, 0), "active": b[0], "bets": b[1], "stake": b[2] or 0,
                    "payout": b[3] or 0, "house": b[4], "bonuses": lg[0], "admin": lg[1], "refunds": lg[2]})
    return out


# ---------------------------------------------------------------- alerts

@router.get("/alerts")
async def alerts(_: Annotated[Admin, require(Section.alerts)], session: DbSession):
    rules = await get_game_settings()
    async with session.begin():
        big = (await session.execute(
            select(Bet, User.mobile).join(User, User.id == Bet.user_id)
            .where(Bet.status == BetStatus.won, Bet.payout >= rules.alert_big_win).order_by(Bet.id.desc()).limit(200)
        )).all()
        heavy = (await session.execute(
            select(Bet.user_id, User.mobile, Bet.period, func.count()).join(User, User.id == Bet.user_id)
            .group_by(Bet.user_id, User.mobile, Bet.period).having(func.count() > rules.alert_bets_per_period)
            .order_by(Bet.period.desc()).limit(200)
        )).all()
        rec = await reconcile(session)
    items = [{"kind": "Big win", "userId": b.user_id, "mobile": m, "at": ms(b.settled_at),
              "detail": f"{b.payout} on {selection_out(b.selection)} ({b.room} {b.period})"} for b, m in big]
    items += [{"kind": "Heavy betting", "userId": u, "mobile": m, "at": None, "detail": f"{n} bets in period {p}"}
              for u, m, p, n in heavy]
    items += [{"kind": "Ledger mismatch", "userId": x["userId"], "mobile": None, "at": None,
               "detail": f"coins {x['balance']} vs ledger {x['ledgerTotal']}"} for x in rec.mismatches]
    items += [{"kind": "Ledger chain broken", "userId": x["userId"], "mobile": None, "at": None,
               "detail": f"row {x['ledgerId']}: expected {x['expected']}, recorded {x['recorded']}"} for x in rec.broken_rows]
    return {"items": items, "bigWins": len(big), "heavyBetting": len(heavy), "mismatches": len(rec.mismatches),
            "brokenRows": len(rec.broken_rows), "negativeBalances": rec.negative_balances, "reconciled": rec.ok,
            "walletTotal": rec.wallet_total, "ledgerTotal": rec.ledger_total}


# ---------------------------------------------------------------- gift codes

def _gift(g: GiftCode, now: datetime) -> dict:
    status = ("disabled" if not g.active else "expired" if g.expires_at and g.expires_at < now
              else "used up" if g.max_uses and g.used_count >= g.max_uses else "active")
    return {"code": g.code, "amount": g.amount, "maxUses": g.max_uses, "used": g.used_count,
            "given": g.amount * g.used_count, "expiresAt": ms(g.expires_at), "active": g.active, "status": status,
            "note": g.note, "createdAt": ms(g.created_at)}


@router.get("/gift-codes")
async def gift_codes(_: Annotated[Admin, require(Section.gift_codes)], session: DbSession,
                     q: Annotated[ListQuery, Depends(list_query)]):
    now = datetime.now(UTC)
    async with session.begin():
        rows, total = await paginate(session, select(GiftCode), q, {"createdAt": GiftCode.created_at,
                                                                     "used": GiftCode.used_count}, GiftCode.created_at)
    return page_out([_gift(g, now) for (g,) in rows], total, q)


class GiftIn(ApiModel):
    code: Annotated[str, StringConstraints(strip_whitespace=True, to_upper=True, pattern=r"^[A-Z0-9]{4,16}$")] | None = None
    amount: Annotated[Decimal, Field(gt=0, max_digits=14, decimal_places=2)]
    max_uses: Annotated[int, Field(ge=0, le=1_000_000)] = 100  # 0 = unlimited
    expires_at: int | None = None  # epoch ms
    note: Annotated[str, StringConstraints(max_length=200)] = ""


@router.post("/gift-codes", status_code=201)
async def create_gift(body: GiftIn, admin: Annotated[Admin, require(Section.gift_codes, write=True)],
                      session: DbSession, client: Client):
    code = body.code or secrets.token_hex(4).upper()
    async with session.begin():
        if await session.get(GiftCode, code) or await session.get(Envelope, code):
            raise Conflict("Code already exists")
        g = GiftCode(code=code, amount=body.amount, max_uses=body.max_uses, note=body.note, created_by=admin.id,
                     expires_at=from_ms(body.expires_at) if body.expires_at else None, active=True, used_count=0)
        session.add(g)
        audit.record(session, admin_id=admin.id, action=f"gift code {code} ({body.amount} x {body.max_uses or 'unlimited'})",
                     target=code, ip=client.ip)
    return _gift(g, datetime.now(UTC))


@router.post("/gift-codes/{code}/toggle")
async def toggle_gift(code: str, admin: Annotated[Admin, require(Section.gift_codes, write=True)],
                      session: DbSession, client: Client):
    async with session.begin():
        g = await session.get(GiftCode, code.upper(), with_for_update=True)
        if g is None:
            raise NotFound("Gift code not found")
        g.active = not g.active
        audit.record(session, admin_id=admin.id, action=f"gift code {'enabled' if g.active else 'disabled'}",
                     target=g.code, ip=client.ip)
    return _gift(g, datetime.now(UTC))


@router.get("/gift-codes/{code}/redemptions")
async def gift_redemptions(code: str, _: Annotated[Admin, require(Section.gift_codes)], session: DbSession):
    async with session.begin():
        rows = (await session.execute(select(GiftRedemption, User.mobile).join(User, User.id == GiftRedemption.user_id)
                                      .where(GiftRedemption.code == code.upper()))).all()
    return [{"userId": r.user_id, "mobile": m, "amount": r.amount, "at": ms(r.created_at)} for r, m in rows]


# ---------------------------------------------------------------- red envelopes

@router.get("/envelopes")
async def envelopes(_: Annotated[Admin, require(Section.red_envelopes)], session: DbSession,
                    q: Annotated[ListQuery, Depends(list_query)],
                    status: Literal["waiting", "claimed", "revoked"] | None = None, user_id: int | None = None):
    stmt = select(Envelope)
    if status:
        stmt = stmt.where(Envelope.status == EnvelopeStatus(status))
    if user_id:
        stmt = stmt.where((Envelope.owner_id == user_id) | (Envelope.claimed_by == user_id))
    async with session.begin():
        rows, total = await paginate(session, stmt, q, {"createdAt": Envelope.created_at, "amount": Envelope.amount},
                                     Envelope.created_at)
        stats = dict((await session.execute(select(Envelope.status, func.count()).group_by(Envelope.status))).all())
        locked = await session.scalar(select(func.coalesce(func.sum(Envelope.amount), 0))
                                      .where(Envelope.status == EnvelopeStatus.waiting))
    return page_out([{"code": e.code, "ownerId": e.owner_id, "amount": e.amount, "status": e.status.value,
                      "claimedBy": e.claimed_by, "claimedAt": ms(e.claimed_at), "createdAt": ms(e.created_at)}
                     for (e,) in rows], total, q, stats={k.value: v for k, v in stats.items()}, waitingCoins=locked)


@router.post("/envelopes/{code}/revoke")
async def revoke_envelope(code: str, admin: Annotated[Admin, require(Section.red_envelopes, write=True)],
                          session: DbSession, client: Client):
    """Only a waiting envelope: it becomes revoked and the creator gets the coins back (envelope_refund)."""
    async with session.begin():
        row = (await session.execute(update(Envelope).where(Envelope.code == code.upper(),
                                                            Envelope.status == EnvelopeStatus.waiting)
                                     .values(status=EnvelopeStatus.revoked)
                                     .returning(Envelope.owner_id, Envelope.amount))).first()
        if row is None:
            raise Conflict("Only a waiting red envelope can be revoked")
        await move_coins(session, row.owner_id, row.amount, LedgerType.envelope_refund, ref=code.upper(),
                         admin_id=admin.id)
        audit.record(session, admin_id=admin.id, action=f"revoke envelope {row.amount}", target=code.upper(),
                     ip=client.ip)
    return {"code": code.upper(), "status": "revoked", "refunded": row.amount}


# ---------------------------------------------------------------- referrals

@router.get("/referrals")
async def referrals(_: Annotated[Admin, require(Section.referrals)], session: DbSession,
                    q: Annotated[ListQuery, Depends(list_query)]):
    invitee = User.__table__.alias("invitee")
    earned = (select(func.coalesce(func.sum(LedgerEntry.delta), 0))
              .where(LedgerEntry.user_id == User.id, LedgerEntry.type == LedgerType.invite_bonus,
                     LedgerEntry.ref.like("invitee %")).scalar_subquery())
    n = func.count(invitee.c.id)
    stmt = (select(User.id, User.mobile, User.invite_code, n.label("n"), earned.label("earned"))
            .join(invitee, invitee.c.invited_by_id == User.id).group_by(User.id))
    async with session.begin():
        rows, total = await paginate(session, stmt, q, {"invited": n}, n)
        referred = await session.scalar(select(func.count()).select_from(User).where(User.invited_by_id.isnot(None)))
        paid = await session.scalar(select(func.coalesce(func.sum(LedgerEntry.delta), 0))
                                    .where(LedgerEntry.type == LedgerType.invite_bonus))
    return page_out([{"id": i, "mobile": m, "code": c, "invited": cnt, "earned": e} for i, m, c, cnt, e in rows],
                    total, q, referredUsers=referred, inviteBonusPaid=paid)


# ---------------------------------------------------------------- luck draw

@router.get("/luck-draws")
async def luck_draws(_: Annotated[Admin, require(Section.luck_draw)], session: DbSession,
                     q: Annotated[ListQuery, Depends(list_query)], user_id: int | None = None):
    stmt = select(LuckDraw, User.mobile).join(User, User.id == LuckDraw.user_id)
    if user_id:
        stmt = stmt.where(LuckDraw.user_id == user_id)
    async with session.begin():
        rows, total = await paginate(session, stmt, q, {"at": LuckDraw.id, "prize": LuckDraw.prize}, LuckDraw.id)
        cnt, given, top = (await session.execute(select(func.count(), func.coalesce(func.sum(LuckDraw.prize), 0),
                                                        func.count().filter(LuckDraw.prize >= 500)))).one()
    return page_out([{"id": d.id, "userId": d.user_id, "mobile": m, "prize": d.prize, "at": ms(d.created_at)}
                     for d, m in rows], total, q,
                    stats={"draws": cnt, "given": given, "average": (given / cnt) if cnt else None, "jackpots": top})


