"""Player and admin authentication, owned by Chat 1. Contract: WORKSPLIT.md, "Auth endpoints".

Sessions
- Access token: JWT, 15 min. Refresh token: JWT whose `jti` is a row in refresh_tokens (one row per issued token).
- Every refresh revokes the used row and issues a new pair in the same `family` (one family = one login).
- A refresh token that was already used comes back -> it was probably copied: every session of that account ends
  (all rows revoked + token_version raised, which also kills access tokens at once).
- Logout deletes the family's rows; a token from a deleted family is simply invalid (no account-wide logout).
- Raising token_version (password reset, force logout, disable) ends all sessions; old tokens then fail quietly.
"""

import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import ratelimit
from app.core.config import get_settings
from app.core.db import get_sessionmaker
from app.core.errors import AppError, Conflict, NotFound, Unauthorized
from app.core.security import (
    AccountDisabled,
    Audience,
    TokenExpired,
    burn_password_check,
    create_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.models import Admin, RefreshToken, User, UserLogin, Wallet
from app.models.enums import AdminRole, LedgerType
from app.schemas.auth import TokenPair
from app.services import audit
from app.services.ledger import move_coins
from app.services.otp import OtpPurpose, get_otp_provider
from app.services.settings import get_game_settings

INVITE_ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"  # no 0/O or 1/I/L
INVITE_LENGTH = 6
LOGIN_MAX_FAILURES, LOGIN_WINDOW_SEC = 10, 900
ADMIN_MAX_FAILURES, ADMIN_WINDOW_SEC = 5, 900


class InvalidCredentials(Unauthorized):
    code, default_message = "INVALID_CREDENTIALS", "Wrong mobile number or password"


class InvalidOtp(AppError):
    code, default_message = "INVALID_OTP", "Wrong or expired verification code"


class AlreadyRegistered(Conflict):
    code, default_message = "ALREADY_REGISTERED", "This mobile number is already registered"


class NotRegistered(NotFound):
    code, default_message = "NOT_REGISTERED", "This mobile number is not registered"


class InvalidInviteCode(AppError):
    code, default_message = "INVALID_INVITE_CODE", "This invite code does not exist"


SESSION_ENDED = "Session ended, please log in again"


@dataclass(frozen=True)
class ClientInfo:
    ip: str = ""
    user_agent: str = ""


# ---------------------------------------------------------------- tokens

def _ttls(aud: Audience) -> tuple[timedelta, timedelta]:
    s = get_settings()
    refresh = timedelta(days=s.JWT_REFRESH_DAYS) if aud == "player" else timedelta(hours=s.ADMIN_REFRESH_HOURS)
    return timedelta(minutes=s.JWT_ACCESS_MIN), refresh


def issue_tokens(
    session: AsyncSession, *, aud: Audience, principal_id: int, token_version: int, family: str | None = None
) -> TokenPair:
    """New access + refresh pair; the refresh row is added to `session` (caller commits)."""
    access_ttl, refresh_ttl = _ttls(aud)
    jti, family = secrets.token_hex(16), family or secrets.token_hex(16)
    access, _ = create_token(sub=principal_id, aud=aud, typ="access", tv=token_version, ttl=access_ttl)
    refresh, expires_at = create_token(
        sub=principal_id, aud=aud, typ="refresh", tv=token_version, ttl=refresh_ttl, extra={"jti": jti, "fam": family}
    )
    session.add(RefreshToken(
        jti=jti, family=family, expires_at=expires_at,
        user_id=principal_id if aud == "player" else None,
        admin_id=principal_id if aud == "admin" else None,
    ))
    return TokenPair(access_token=access, refresh_token=refresh, expires_in=int(access_ttl.total_seconds()))


async def revoke_all_sessions(session: AsyncSession, *, aud: Audience, principal_id: int) -> None:
    """Mark every refresh token of the account revoked. Callers also raise token_version."""
    owner = RefreshToken.user_id if aud == "player" else RefreshToken.admin_id
    await session.execute(
        update(RefreshToken).where(owner == principal_id, RefreshToken.revoked.is_(False)).values(revoked=True)
    )


def _ensure_active(principal: User | Admin) -> None:
    if isinstance(principal, User):
        if principal.deleted_at is not None:
            raise Unauthorized(SESSION_ENDED)
        if principal.disabled:
            raise AccountDisabled()
    elif not principal.active:
        raise AccountDisabled("This admin account is disabled")


async def end_sessions(session: AsyncSession, user_id: int) -> TokenPair:
    """CR-1: end every session of a player (e.g. after a password change) and return a new pair for this device.
    Call inside the caller's transaction."""
    user = await session.get(User, user_id, with_for_update=True)
    if user is None:
        raise Unauthorized(SESSION_ENDED)
    user.token_version += 1
    await revoke_all_sessions(session, aud="player", principal_id=user_id)
    return issue_tokens(session, aud="player", principal_id=user_id, token_version=user.token_version)


async def rotate(session: AsyncSession, refresh_token: str, aud: Audience) -> TokenPair:
    try:
        claims = decode_token(refresh_token, aud=aud, typ="refresh")
    except TokenExpired as exc:
        raise Unauthorized("Session expired, please log in again") from exc
    principal_id = int(claims["sub"])
    model = User if aud == "player" else Admin
    reused, pair = False, None
    async with session.begin():
        principal = await session.get(model, principal_id, with_for_update=True)
        row = await session.get(RefreshToken, claims.get("jti", ""), with_for_update=True)
        if principal is None or principal.token_version != claims["tv"] or row is None:
            raise Unauthorized(SESSION_ENDED)  # sessions were ended on purpose, or logged out
        if row.revoked:
            # This token was already exchanged once: someone may have copied it. End every session.
            await revoke_all_sessions(session, aud=aud, principal_id=principal_id)
            principal.token_version += 1
            reused = True
        else:
            _ensure_active(principal)
            row.revoked = True
            pair = issue_tokens(
                session, aud=aud, principal_id=principal_id, token_version=principal.token_version, family=row.family
            )
    if reused or pair is None:
        raise Unauthorized(SESSION_ENDED)
    return pair


async def logout(session: AsyncSession, refresh_token: str, aud: Audience) -> None:
    """End this login (its token family). Invalid or expired tokens are ignored."""
    try:
        claims = decode_token(refresh_token, aud=aud, typ="refresh")
    except AppError:
        return
    if family := claims.get("fam"):
        async with session.begin():
            await session.execute(delete(RefreshToken).where(RefreshToken.family == family))


# ---------------------------------------------------------------- players

def _new_invite_code() -> str:
    return "".join(secrets.choice(INVITE_ALPHABET) for _ in range(INVITE_LENGTH))


async def _registered(session: AsyncSession, mobile: str) -> bool:
    return await session.scalar(select(User.id).where(User.mobile == mobile)) is not None


async def send_otp(session: AsyncSession, *, mobile: str, purpose: OtpPurpose, client: ClientInfo) -> None:
    await ratelimit.hit(f"otp-ip:{client.ip}", 30, 3600, message="Too many codes requested. Try again later.")
    async with session.begin():
        registered = await _registered(session, mobile)
    if purpose == "register" and registered:
        raise AlreadyRegistered()
    if purpose == "forgot" and not registered:
        raise NotRegistered()
    await ratelimit.hit(f"otp:{purpose}:{mobile}", 1, 60, message="Please wait a minute before asking for a new code.")
    await ratelimit.hit(f"otp-hour:{mobile}", 5, 3600, message="Too many codes requested. Try again later.")
    await get_otp_provider().send(mobile, purpose)


async def register(
    session: AsyncSession, *, mobile: str, password: str, otp: str, invite_code: str | None, client: ClientInfo
) -> TokenPair:
    if not await get_otp_provider().verify(mobile, "register", otp):
        raise InvalidOtp()
    password_hash = await hash_password(password)
    rules = await get_game_settings()
    for _ in range(5):
        try:
            async with session.begin():
                if await _registered(session, mobile):
                    raise AlreadyRegistered()
                inviter_id = None
                if invite_code:
                    inviter_id = await session.scalar(
                        select(User.id).where(User.invite_code == invite_code, User.deleted_at.is_(None))
                    )
                    if inviter_id is None:
                        raise InvalidInviteCode()
                now = datetime.now(UTC)
                # As in the mock: the register bonus is the first day's daily bonus, so its 24 h timer starts now.
                user = User(
                    mobile=mobile, password_hash=password_hash, invite_code=_new_invite_code(),
                    invited_by_id=inviter_id, last_login_at=now, last_bonus_at=now,
                )
                session.add(user)
                await session.flush()
                session.add(Wallet(user_id=user.id))
                session.add(UserLogin(user_id=user.id, ip=client.ip, user_agent=client.user_agent))
                await session.flush()  # the wallet row must exist before coins move
                await _pay_signup_bonuses(session, user, inviter_id, invite_code, rules.daily_bonus, rules.invite_bonus)
                return issue_tokens(session, aud="player", principal_id=user.id, token_version=user.token_version)
        except IntegrityError:
            # Same mobile registered at the same moment, or (rarely) an invite-code clash: check again.
            continue
    raise AppError("Could not create the account, please try again")


async def _pay_signup_bonuses(
    session: AsyncSession, user: User, inviter_id: int | None, invite_code: str | None,
    register_bonus: Decimal, invite_bonus: Decimal,
) -> None:
    """Register bonus (= daily bonus setting) and, with a valid invite code, the invite bonus for both sides."""
    if register_bonus > 0:
        await move_coins(session, user.id, register_bonus, LedgerType.register_bonus)
    if inviter_id is not None and invite_bonus > 0:
        # No deadlock risk: other transactions can't see the new user's wallet before this one commits,
        # so the inviter's wallet is the only row anyone else could be waiting for.
        await move_coins(session, inviter_id, invite_bonus, LedgerType.invite_bonus, ref=f"invitee ****{user.mobile[-4:]}")
        await move_coins(session, user.id, invite_bonus, LedgerType.invite_bonus, ref=f"invited by {invite_code}")


async def login(session: AsyncSession, *, mobile: str, password: str, client: ClientInfo) -> TokenPair:
    key = f"login:{mobile}"
    await ratelimit.check_failures(key, LOGIN_MAX_FAILURES, message="Too many failed logins. Try again later.")
    async with session.begin():
        user = await session.scalar(select(User).where(User.mobile == mobile, User.deleted_at.is_(None)))
    if user is None:
        await burn_password_check(password)
    if user is None or not await verify_password(password, user.password_hash):
        await ratelimit.record_failure(key, LOGIN_WINDOW_SEC)
        raise InvalidCredentials()
    if user.disabled:
        raise AccountDisabled()
    await ratelimit.clear_failures(key)
    async with session.begin():
        await session.execute(update(User).where(User.id == user.id).values(last_login_at=func.now()))
        session.add(UserLogin(user_id=user.id, ip=client.ip, user_agent=client.user_agent))
        return issue_tokens(session, aud="player", principal_id=user.id, token_version=user.token_version)


async def reset_password(session: AsyncSession, *, mobile: str, otp: str, new_password: str) -> None:
    if not await get_otp_provider().verify(mobile, "forgot", otp):
        raise InvalidOtp()
    password_hash = await hash_password(new_password)
    async with session.begin():
        user = await session.scalar(
            select(User).where(User.mobile == mobile, User.deleted_at.is_(None)).with_for_update()
        )
        if user is None:
            raise NotRegistered()
        user.password_hash = password_hash
        user.token_version += 1  # ends every existing session
        await revoke_all_sessions(session, aud="player", principal_id=user.id)
    await ratelimit.clear_failures(f"login:{mobile}")


# ---------------------------------------------------------------- admins

async def admin_login(session: AsyncSession, *, username: str, password: str, client: ClientInfo) -> TokenPair:
    key = f"admin-login:{username}:{client.ip}"
    await ratelimit.check_failures(key, ADMIN_MAX_FAILURES, message="Too many failed logins. Try again in 15 minutes.")
    async with session.begin():
        admin = await session.scalar(select(Admin).where(Admin.username == username))
    if admin is None:
        await burn_password_check(password)
    if admin is None or not await verify_password(password, admin.password_hash):
        await ratelimit.record_failure(key, ADMIN_WINDOW_SEC)
        raise InvalidCredentials("Wrong username or password")
    if not admin.active:
        raise AccountDisabled("This admin account is disabled")
    await ratelimit.clear_failures(key)
    async with session.begin():
        audit.record(session, admin_id=admin.id, action="login", ip=client.ip)
        return issue_tokens(session, aud="admin", principal_id=admin.id, token_version=admin.token_version)


async def seed_default_admin() -> None:
    """Create the super admin from ADMIN_SEED_USERNAME / ADMIN_SEED_PASSWORD when no admin exists yet."""
    settings = get_settings()
    async with get_sessionmaker()() as session:
        try:
            async with session.begin():
                if await session.scalar(select(func.count()).select_from(Admin)):
                    return
                session.add(Admin(
                    username=settings.ADMIN_SEED_USERNAME.strip().lower(),
                    password_hash=await hash_password(settings.ADMIN_SEED_PASSWORD),
                    role=AdminRole.super,
                ))
        except IntegrityError:
            pass  # another worker seeded it at the same moment

