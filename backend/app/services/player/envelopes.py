"""Red envelopes (player to player) and gift codes (from admins). Owned by Chat 2.

- Create: the creator's password is checked, then the envelope row and the `envelope_out` debit share one
  transaction (not enough coins = no envelope).
- Claim: `waiting -> claimed` by a conditional UPDATE; coins move only if a row came back.
  Chat 1 may revoke (`waiting -> revoked`, with refund) through the same kind of update, so a claim and a revoke
  can never both win.
- Gift code: `used_count` rises only while the code is active, unexpired and under max_uses, and the
  gift_redemptions row (one per player) is written in the same transaction.
"""

import secrets
from decimal import Decimal

from sqlalchemy import func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import ratelimit
from app.core.errors import AppError, Conflict, NotFound
from app.core.security import verify_password
from app.models import Envelope, GiftCode, GiftRedemption, User
from app.models.enums import EnvelopeStatus, LedgerType
from app.schemas.common import Page, PageParams
from app.schemas.player.rewards import EnvelopeCreated, EnvelopeOut, RedeemOut
from app.services.ledger import move_coins
from app.services.player.profile import WrongPassword
from app.services.player.rewards import AlreadyClaimed
from app.services.settings import get_game_settings

CODE_ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"
CODE_LENGTH = 10
PASSWORD_MAX_FAILURES, PASSWORD_WINDOW_SEC = 5, 900
REDEEM_LIMIT, REDEEM_WINDOW_SEC = 20, 60


class InvalidCode(NotFound):
    code, default_message = "INVALID_CODE", "Invalid code"


def _new_code() -> str:
    return "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))


def _tail(mobile: str | None) -> str | None:
    return f"****{mobile[-4:]}" if mobile else None


async def create_envelope(session: AsyncSession, user_id: int, amount: Decimal, password: str) -> EnvelopeCreated:
    rules = await get_game_settings()
    if amount < rules.envelope_min:
        raise AppError(f"Minimum {rules.envelope_min:g} coins", code="BELOW_MINIMUM")
    key = f"envelope-password:{user_id}"
    await ratelimit.check_failures(key, PASSWORD_MAX_FAILURES, message="Too many wrong passwords. Try again later.")
    async with session.begin():
        password_hash = await session.scalar(select(User.password_hash).where(User.id == user_id))
    if not await verify_password(password, password_hash):
        await ratelimit.record_failure(key, PASSWORD_WINDOW_SEC)
        raise WrongPassword("Wrong login password")
    await ratelimit.clear_failures(key)
    for _ in range(5):
        code = _new_code()
        async with session.begin():
            if await session.scalar(select(Envelope.code).where(Envelope.code == code)) is not None:
                continue  # astronomically rare: draw another code
            envelope = Envelope(code=code, owner_id=user_id, amount=amount, status=EnvelopeStatus.waiting)
            session.add(envelope)
            await session.flush()
            coins = await move_coins(session, user_id, -amount, LedgerType.envelope_out, ref=code)
            await session.refresh(envelope)
            return EnvelopeCreated(
                code=code, amount=amount, status=envelope.status, claimed_by=None, claimed_at=None,
                at=envelope.created_at, coins=coins,
            )
    raise AppError("Could not create the envelope, please try again")


async def list_envelopes(session: AsyncSession, user_id: int, page: PageParams) -> Page[EnvelopeOut]:
    claimer = User.__table__.alias("claimer")
    async with session.begin():
        total = await session.scalar(select(func.count()).select_from(Envelope).where(Envelope.owner_id == user_id))
        rows = (
            await session.execute(
                select(Envelope, claimer.c.mobile)
                .outerjoin(claimer, claimer.c.id == Envelope.claimed_by)
                .where(Envelope.owner_id == user_id)
                .order_by(Envelope.created_at.desc())
                .limit(page.size).offset(page.offset)
            )
        ).all()
    items = [
        EnvelopeOut(code=e.code, amount=e.amount, status=e.status, claimed_by=_tail(m), claimed_at=e.claimed_at, at=e.created_at)
        for e, m in rows
    ]
    return Page[EnvelopeOut](items=items, total=total or 0, page=page.page, size=page.size)


async def redeem(session: AsyncSession, user_id: int, code: str) -> RedeemOut:
    """A gift code or a red envelope code. Gift codes are checked first, as in the mock."""
    await ratelimit.hit(f"redeem:{user_id}", REDEEM_LIMIT, REDEEM_WINDOW_SEC, message="Too many attempts. Try again in a minute.")
    async with session.begin():
        gift = await session.get(GiftCode, code)
        if gift is not None:
            return await _redeem_gift(session, user_id, gift)
        return await _claim_envelope(session, user_id, code)


async def _redeem_gift(session: AsyncSession, user_id: int, gift: GiftCode) -> RedeemOut:
    amount = await session.scalar(
        update(GiftCode)
        .where(
            GiftCode.code == gift.code, GiftCode.active.is_(True),
            or_(GiftCode.expires_at.is_(None), GiftCode.expires_at > func.now()),
            or_(GiftCode.max_uses == 0, GiftCode.used_count < GiftCode.max_uses),
        )
        .values(used_count=GiftCode.used_count + 1)
        .returning(GiftCode.amount)
    )
    if amount is None:
        await session.refresh(gift)
        if not gift.active:
            raise Conflict("This code is disabled", code="CODE_DISABLED")
        if gift.max_uses and gift.used_count >= gift.max_uses:
            raise Conflict("This code has been fully used", code="CODE_USED_UP")
        raise Conflict("This code has expired", code="CODE_EXPIRED")
    first_time = await session.scalar(
        insert(GiftRedemption).values(code=gift.code, user_id=user_id, amount=amount)
        .on_conflict_do_nothing().returning(GiftRedemption.user_id)
    )
    if first_time is None:
        raise AlreadyClaimed("You have already used this code")  # rollback also undoes used_count + 1
    coins = await move_coins(session, user_id, amount, LedgerType.gift_code, ref=gift.code)
    return RedeemOut(kind="gift", amount=amount, coins=coins)


async def _claim_envelope(session: AsyncSession, user_id: int, code: str) -> RedeemOut:
    amount = await session.scalar(
        update(Envelope)
        .where(Envelope.code == code, Envelope.status == EnvelopeStatus.waiting, Envelope.owner_id != user_id)
        .values(status=EnvelopeStatus.claimed, claimed_by=user_id, claimed_at=func.now())
        .returning(Envelope.amount)
    )
    if amount is None:
        envelope = await session.get(Envelope, code)
        if envelope is None or envelope.status is EnvelopeStatus.revoked:
            raise InvalidCode()
        if envelope.owner_id == user_id:
            raise Conflict("You cannot receive your own red envelope", code="OWN_ENVELOPE")
        raise AlreadyClaimed("This red envelope has already been received")
    coins = await move_coins(session, user_id, amount, LedgerType.envelope_in, ref=code)
    return RedeemOut(kind="envelope", amount=amount, coins=coins)
