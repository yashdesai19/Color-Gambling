"""Player profile: /api/me, nickname, password change. Owned by Chat 2.

Chat 2 may change `users.nickname` and `users.password_hash` (WORKSPLIT.md); `token_version` belongs to Chat 1.
"""

from decimal import Decimal

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import ratelimit
from app.core.errors import AppError, Conflict, NotFound
from app.core.security import hash_password, verify_password
from app.models import User, Wallet
from app.schemas.auth import TokenPair
from app.schemas.player.me import MeOut
from app.services.auth import end_sessions

PASSWORD_MAX_FAILURES, PASSWORD_WINDOW_SEC = 5, 900


class WrongPassword(AppError):
    # 400, never 401: the frontend reads a 401 on a logged-in call as "session over" and logs the player out.
    code, default_message = "WRONG_PASSWORD", "Current password is incorrect"


class SamePassword(AppError):
    code, default_message = "SAME_PASSWORD", "The new password must be different from the current one"


async def get_me(session: AsyncSession, user_id: int) -> MeOut:
    async with session.begin():
        row = (
            await session.execute(
                select(
                    User.id, User.mobile, User.nickname, User.invite_code, User.created_at, User.last_login_at,
                    User.last_bonus_at, Wallet.balance, Wallet.total_staked,
                )
                .outerjoin(Wallet, Wallet.user_id == User.id)
                .where(User.id == user_id, User.deleted_at.is_(None))
            )
        ).one_or_none()
    if row is None:
        raise NotFound("Account not found")
    return MeOut(
        id=row.id, mobile=row.mobile, nickname=row.nickname, invite_code=row.invite_code,
        coins=row.balance if row.balance is not None else Decimal(0),
        total_staked=row.total_staked if row.total_staked is not None else Decimal(0),
        created_at=row.created_at, last_login_at=row.last_login_at, last_bonus_at=row.last_bonus_at,
    )


async def set_nickname(session: AsyncSession, user_id: int, nickname: str) -> MeOut:
    async with session.begin():
        await session.execute(update(User).where(User.id == user_id).values(nickname=nickname))
    return await get_me(session, user_id)


async def change_password(session: AsyncSession, user_id: int, old_password: str, new_password: str) -> TokenPair:
    """Check the current password (5 wrong tries per 15 min), store the new hash and end every other session.

    Returns a new token pair for this device (CR-1: Chat 1's end_sessions raises token_version).
    """
    key = f"password-change:{user_id}"
    await ratelimit.check_failures(key, PASSWORD_MAX_FAILURES, message="Too many wrong passwords. Try again later.")
    async with session.begin():
        current_hash = await session.scalar(select(User.password_hash).where(User.id == user_id))
    if current_hash is None:
        raise NotFound("Account not found")
    if not await verify_password(old_password, current_hash):
        await ratelimit.record_failure(key, PASSWORD_WINDOW_SEC)
        raise WrongPassword()
    if old_password == new_password:
        raise SamePassword()
    new_hash = await hash_password(new_password)
    async with session.begin():
        # Only if nobody changed or reset the password since we checked it (a parallel change would be lost).
        result = await session.execute(
            update(User).where(User.id == user_id, User.password_hash == current_hash).values(password_hash=new_hash)
        )
        if result.rowcount != 1:
            raise Conflict("Your password was changed meanwhile. Please try again.")
        pair = await end_sessions(session, user_id)
    await ratelimit.clear_failures(key)
    return pair
