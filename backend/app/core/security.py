"""Passwords (bcrypt) and JWTs, owned by Chat 1. See WORKSPLIT.md, "Auth"."""

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

import bcrypt
import jwt

from app.core.config import get_settings
from app.core.errors import Forbidden, Unauthorized

Audience = Literal["player", "admin"]
TokenType = Literal["access", "refresh"]
ALGORITHM = "HS256"


class TokenExpired(Unauthorized):
    code, default_message = "TOKEN_EXPIRED", "Session expired"


class AccountDisabled(Forbidden):
    code, default_message = "ACCOUNT_DISABLED", "This account has been disabled"


def _hash(password: str, rounds: int) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt(rounds=rounds)).decode()


def _check(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode(), hashed.encode())
    except ValueError:  # malformed hash or password over 72 bytes
        return False


async def hash_password(password: str) -> str:
    """bcrypt hash, computed in a worker thread so the event loop keeps serving other requests."""
    return await asyncio.to_thread(_hash, password, get_settings().BCRYPT_ROUNDS)


async def verify_password(password: str, hashed: str) -> bool:
    return await asyncio.to_thread(_check, password, hashed)


_dummy: dict[str, str] = {}


async def burn_password_check(password: str) -> None:
    """Take as long as a real check when the account doesn't exist, so timing doesn't reveal which accounts exist."""
    if "hash" not in _dummy:
        _dummy["hash"] = await hash_password("not-a-real-password")
    await verify_password(password, _dummy["hash"])


def create_token(
    *, sub: int, aud: Audience, typ: TokenType, tv: int, ttl: timedelta, extra: dict[str, Any] | None = None
) -> tuple[str, datetime]:
    """Signed JWT. `tv` is the account's token_version: raising it ends every session at once."""
    settings = get_settings()
    now = datetime.now(UTC)
    expires_at = now + ttl
    claims = {
        "iss": settings.JWT_ISSUER, "sub": str(sub), "aud": aud, "typ": typ, "tv": tv,
        "iat": now, "exp": expires_at, **(extra or {}),
    }
    return jwt.encode(claims, settings.JWT_SECRET, algorithm=ALGORITHM), expires_at


def decode_token(token: str, *, aud: Audience, typ: TokenType) -> dict[str, Any]:
    """Verify signature, issuer, audience, type and expiry. Raises TokenExpired or Unauthorized."""
    settings = get_settings()
    try:
        claims = jwt.decode(
            token, settings.JWT_SECRET, algorithms=[ALGORITHM], audience=aud, issuer=settings.JWT_ISSUER,
            options={"require": ["iss", "sub", "aud", "typ", "tv", "iat", "exp"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise TokenExpired() from exc
    except jwt.PyJWTError as exc:
        raise Unauthorized() from exc
    if claims["typ"] != typ:
        raise Unauthorized()
    return claims
