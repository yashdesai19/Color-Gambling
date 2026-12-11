"""Admin > Users: search, filters, server-side paging, detail tabs, coins, profile, bulk, disable, logout, reset."""

from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import Field, StringConstraints
from sqlalchemy import case, func, or_, select

from app.api.admin.common import ListQuery, list_query, page_out, paginate
from app.api.deps import Client, DbSession, require
from app.core.errors import AppError, NotFound
from app.models import Admin, Bet, LedgerEntry, Message, MessageRecipient, SignIn, User, UserLogin, Wallet
from app.models.enums import Audience, BetStatus, LedgerType
from app.permissions import Section
from app.schemas.common import ApiModel, to_ms
from app.services import audit, events
from app.services.auth import revoke_all_sessions
from app.services.game import selection_out, vip_of
from app.services.ledger import InsufficientBalance, move_coins
from app.services.settings import get_game_settings

router = APIRouter(prefix="/users", tags=["admin users"])
Reader = Annotated[Admin, require(Section.users)]
Writer = Annotated[Admin, require(Section.users, write=True)]
Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


def ms(value: datetime | None) -> int | None:
    return to_ms(value) if value else None


def _stats():
    settled = Bet.status.in_([BetStatus.won, BetStatus.lost])
    return (
        select(
            Bet.user_id,
            func.count().label("bets"),
            func.count().filter(Bet.status == BetStatus.pending).label("pending"),
            func.count().filter(settled).label("settled"),
            func.count().filter(Bet.status == BetStatus.won).label("won"),
            func.coalesce(func.sum(case((settled, Bet.payout - Bet.amount), else_=0)), 0).label("net"),
        ).group_by(Bet.user_id).subquery()
    )


# ---------------------------------------------------------------- list / detail

@router.get("")
async def list_users(
    _: Reader, session: DbSession, q: Annotated[ListQuery, Depends(list_query)],
    search: Annotated[str | None, Query(max_length=40)] = None,
    status: Literal["all", "active", "disabled", "vip"] = "all",
):
    rules = await get_game_settings()
    s = _stats()
    stmt = (
        select(User, Wallet.balance, Wallet.total_staked, func.coalesce(s.c.bets, 0).label("bets"),
               func.coalesce(s.c.net, 0).label("net"))
        .join(Wallet, Wallet.user_id == User.id).outerjoin(s, s.c.user_id == User.id)
        .where(User.deleted_at.is_(None))
    )
    if search:
        stmt = stmt.where(or_(User.mobile.contains(search), User.nickname.ilike(f"%{search}%")))
    if status == "active":
        stmt = stmt.where(User.disabled.is_(False))
    elif status == "disabled":
        stmt = stmt.where(User.disabled.is_(True))
    elif status == "vip" and len(rules.vip_levels) > 2:
        stmt = stmt.where(Wallet.total_staked >= rules.vip_levels[2])
    sortable = {"createdAt": User.created_at, "mobile": User.mobile, "coins": Wallet.balance,
                "staked": Wallet.total_staked, "bets": func.coalesce(s.c.bets, 0), "net": func.coalesce(s.c.net, 0),
                "lastLoginAt": User.last_login_at}
    async with session.begin():
        rows, total = await paginate(session, stmt, q, sortable, User.created_at)
    return page_out([{
        "id": u.id, "mobile": u.mobile, "nickname": u.nickname, "coins": bal, "totalStaked": staked,
        "vip": vip_of(staked, rules.vip_levels), "bets": bets, "net": net, "disabled": u.disabled,
        "tags": u.tags, "createdAt": ms(u.created_at), "lastLoginAt": ms(u.last_login_at),
    } for u, bal, staked, bets, net in rows], total, q)


async def _user(session, user_id: int, lock: bool = False) -> User:
    user = await session.get(User, user_id, with_for_update=lock)
    if user is None or user.deleted_at is not None:
        raise NotFound("User not found")
    return user


@router.get("/{user_id}")
async def user_detail(user_id: int, _: Reader, session: DbSession):
    rules = await get_game_settings()
    async with session.begin():
        u = await _user(session, user_id)
        wallet = await session.get(Wallet, user_id)
        s = _stats()
        st = (await session.execute(select(s).where(s.c.user_id == user_id))).first()
        inviter = await session.scalar(select(User.mobile).where(User.id == u.invited_by_id)) if u.invited_by_id else None
        invites = await session.scalar(select(func.count()).select_from(User).where(User.invited_by_id == user_id))
        streak = await session.scalar(select(SignIn.streak_day).where(SignIn.user_id == user_id)
                                      .order_by(SignIn.day.desc()).limit(1))
        logins = (await session.scalars(select(UserLogin).where(UserLogin.user_id == user_id)
                                        .order_by(UserLogin.id.desc()).limit(50))).all()
    bets, pending, settled, won, net = (st.bets, st.pending, st.settled, st.won, st.net) if st else (0, 0, 0, 0, 0)
    return {
        "id": u.id, "mobile": u.mobile, "nickname": u.nickname, "inviteCode": u.invite_code, "invitedBy": inviter,
        "invites": invites, "disabled": u.disabled, "note": u.note, "tags": u.tags,
        "createdAt": ms(u.created_at), "lastLoginAt": ms(u.last_login_at), "lastBonusAt": ms(u.last_bonus_at),
        "coins": wallet.balance, "totalStaked": wallet.total_staked, "vip": vip_of(wallet.total_staked, rules.vip_levels),
        "bets": bets, "pending": pending, "winRate": round(won / settled, 4) if settled else None, "net": net,
        "signInStreak": streak or 0,
        "logins": [{"at": ms(x.at), "ip": x.ip, "userAgent": x.user_agent} for x in logins],
    }


@router.get("/{user_id}/bets")
async def user_bets(user_id: int, _: Reader, session: DbSession,
                    q: Annotated[ListQuery, Depends(list_query)]):
    async with session.begin():
        rows, total = await paginate(session, select(Bet).where(Bet.user_id == user_id), q,
                                     {"createdAt": Bet.created_at, "amount": Bet.amount, "payout": Bet.payout},
                                     Bet.id)
    return page_out([bet_row(b) for (b,) in rows], total, q)


@router.get("/{user_id}/ledger")
async def user_ledger(user_id: int, _: Reader, session: DbSession,
                      q: Annotated[ListQuery, Depends(list_query)]):
    async with session.begin():
        rows, total = await paginate(session, select(LedgerEntry).where(LedgerEntry.user_id == user_id), q,
                                     {"createdAt": LedgerEntry.id}, LedgerEntry.id)
    return page_out([{"id": e.id, "type": e.type.value, "delta": e.delta, "balance": e.balance_after,
                      "ref": e.ref, "at": ms(e.created_at)} for (e,) in rows], total, q)


@router.get("/{user_id}/invites")
async def user_invites(user_id: int, _: Reader, session: DbSession):
    async with session.begin():
        rows = (await session.execute(
            select(User.id, User.mobile, User.created_at, Wallet.balance)
            .join(Wallet, Wallet.user_id == User.id).where(User.invited_by_id == user_id).order_by(User.id.desc())
        )).all()
    return [{"id": i, "mobile": m, "createdAt": ms(c), "coins": b} for i, m, c, b in rows]


def bet_row(b: Bet, mobile: str | None = None):
    row = {"id": b.id, "userId": b.user_id, "room": b.room, "period": b.period,
           "selection": selection_out(b.selection), "amount": b.amount, "status": b.status.value,
           "result": b.result, "payout": b.payout, "voidReason": b.void_reason or None,
           "createdAt": ms(b.created_at), "settledAt": ms(b.settled_at)}
    if mobile is not None:
        row["mobile"] = mobile
    return row


# ---------------------------------------------------------------- writes

class CoinsIn(ApiModel):
    amount: Annotated[Decimal, Field(max_digits=14, decimal_places=2)]  # + adds, - removes
    reason: Reason


@router.post("/{user_id}/coins")
async def adjust_coins(user_id: int, body: CoinsIn, admin: Writer, session: DbSession, client: Client):
    if body.amount == 0:
        raise AppError("Enter an amount", code="VALIDATION_ERROR", status=422)
    try:
        async with session.begin():
            await _user(session, user_id)
            balance = await move_coins(session, user_id, body.amount, LedgerType.admin_adjust, ref=body.reason,
                                       admin_id=admin.id)
            audit.record(session, admin_id=admin.id, action=f"coins {body.amount:+f}", target=f"user {user_id}",
                         details={"reason": body.reason}, ip=client.ip)
    except InsufficientBalance as exc:
        raise InsufficientBalance("Cannot go below 0") from exc
    return {"coins": balance}


class ProfileIn(ApiModel):
    nickname: Annotated[str, StringConstraints(strip_whitespace=True, max_length=40)] | None = None
    note: Annotated[str, StringConstraints(max_length=2000)] | None = None
    tags: list[Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=30)]] | None = Field(
        None, max_length=20)


@router.patch("/{user_id}")
async def update_profile(user_id: int, body: ProfileIn, admin: Writer, session: DbSession, client: Client):
    changes = body.model_dump(exclude_none=True, by_alias=False)
    if "tags" in changes:
        changes["tags"] = list(dict.fromkeys(changes["tags"]))
    async with session.begin():
        u = await _user(session, user_id, lock=True)
        for k, v in changes.items():
            setattr(u, k, v)
        audit.record(session, admin_id=admin.id, action=f"profile {', '.join(changes) or 'unchanged'}",
                     target=f"user {user_id}", details={k: v for k, v in changes.items() if k != "note"}, ip=client.ip)
    return {"nickname": u.nickname, "note": u.note, "tags": u.tags}


async def _end_sessions(session, u: User) -> None:
    u.token_version += 1
    await revoke_all_sessions(session, aud="player", principal_id=u.id)


async def _set_disabled(session, admin: Admin, user_id: int, disabled: bool, ip: str) -> None:
    u = await _user(session, user_id, lock=True)
    u.disabled = disabled
    if disabled:
        await _end_sessions(session, u)
    audit.record(session, admin_id=admin.id, action="disable" if disabled else "enable", target=f"user {user_id}", ip=ip)


@router.post("/{user_id}/disable")
async def disable(user_id: int, admin: Writer, session: DbSession, client: Client):
    async with session.begin():
        await _set_disabled(session, admin, user_id, True, client.ip)
    await events.publish_user(user_id, {"type": "force_logout"})
    return {"disabled": True}


@router.post("/{user_id}/enable")
async def enable(user_id: int, admin: Writer, session: DbSession, client: Client):
    async with session.begin():
        await _set_disabled(session, admin, user_id, False, client.ip)
    return {"disabled": False}


@router.post("/{user_id}/force-logout")
async def force_logout(user_id: int, admin: Writer, session: DbSession, client: Client):
    async with session.begin():
        await _end_sessions(session, await _user(session, user_id, lock=True))
        audit.record(session, admin_id=admin.id, action="force logout", target=f"user {user_id}", ip=client.ip)
    await events.publish_user(user_id, {"type": "force_logout"})
    return {"ok": True}


@router.post("/{user_id}/reset-limits")
async def reset_limits(user_id: int, admin: Writer, session: DbSession, client: Client):
    """The daily bonus can be claimed again right away."""
    async with session.begin():
        (await _user(session, user_id, lock=True)).last_bonus_at = None
        audit.record(session, admin_id=admin.id, action="reset daily limits", target=f"user {user_id}", ip=client.ip)
    return {"ok": True}


@router.post("/{user_id}/reset")
async def reset_user(user_id: int, admin: Writer, session: DbSession, client: Client):
    """Coins to 0 (through the ledger), nickname, note and tags cleared. History is kept."""
    async with session.begin():
        u = await _user(session, user_id, lock=True)
        balance = await session.scalar(select(Wallet.balance).where(Wallet.user_id == user_id))
        if balance:
            await move_coins(session, user_id, -balance, LedgerType.admin_adjust, ref="account reset", admin_id=admin.id)
        u.nickname, u.note, u.tags = "", "", []
        audit.record(session, admin_id=admin.id, action="reset user", target=f"user {user_id}", ip=client.ip)
    return {"ok": True}


@router.delete("/{user_id}")
async def delete_user(user_id: int, admin: Writer, session: DbSession, client: Client):
    """Soft delete: the account can't log in and disappears from lists; ledger and bets stay for the books."""
    async with session.begin():
        u = await _user(session, user_id, lock=True)
        u.deleted_at, u.disabled = datetime.now(UTC), True
        await _end_sessions(session, u)
        audit.record(session, admin_id=admin.id, action="delete user", target=f"user {user_id}", ip=client.ip)
    await events.publish_user(user_id, {"type": "force_logout"})
    return {"ok": True}


class BulkIn(ApiModel):
    user_ids: list[int] = Field(min_length=1, max_length=500)
    action: Literal["coins", "disable", "enable", "message"]
    amount: Annotated[Decimal, Field(gt=0, max_digits=14, decimal_places=2)] | None = None
    reason: Reason | None = None
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)] | None = None
    body: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000)] | None = None


@router.post("/bulk")
async def bulk(body: BulkIn, admin: Writer, session: DbSession, client: Client):
    ids = sorted(set(body.user_ids))  # ascending: no deadlocks between wallets
    async with session.begin():
        found = (await session.scalars(select(User.id).where(User.id.in_(ids), User.deleted_at.is_(None)))).all()
        if body.action == "coins":
            if body.amount is None:
                raise AppError("Enter an amount", code="VALIDATION_ERROR", status=422)
            for uid in found:
                await move_coins(session, uid, body.amount, LedgerType.admin_adjust,
                                 ref=body.reason or "bulk top-up", admin_id=admin.id)
        elif body.action in ("disable", "enable"):
            for uid in found:
                await _set_disabled(session, admin, uid, body.action == "disable", client.ip)
        else:
            if not (body.title and body.body):
                raise AppError("Title and message are required", code="VALIDATION_ERROR", status=422)
            msg = Message(audience=Audience.list, title=body.title, body=body.body, created_by=admin.id)
            session.add(msg)
            await session.flush()
            session.add_all([MessageRecipient(message_id=msg.id, user_id=uid) for uid in found])
        audit.record(session, admin_id=admin.id, action=f"bulk {body.action} ({len(found)} users)",
                     details={"userIds": list(found), "amount": str(body.amount) if body.amount else None},
                     ip=client.ip)
    if body.action == "disable":
        for uid in found:
            await events.publish_user(uid, {"type": "force_logout"})
    if body.action == "message":
        for uid in found:
            await events.publish_user(uid, {"type": "message_new", "id": msg.id, "title": msg.title})
    return {"affected": len(found)}


