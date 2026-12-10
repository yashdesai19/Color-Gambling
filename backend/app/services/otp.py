"""One-time codes behind a provider interface, owned by Chat 1.

OTP_PROVIDER=mock (dev/test): nothing is sent and any 4-6 digit code passes. Refused in production.
OTP_PROVIDER=sms: a 6-digit code is stored (hashed) in Redis for 5 minutes and checked at most 5 times.
                  Connect a real SMS gateway by passing `deliver` (see _no_gateway).
"""

import hashlib
import hmac
import re
import secrets
from collections.abc import Awaitable, Callable
from typing import Literal, Protocol

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.redis import get_redis

OtpPurpose = Literal["register", "forgot"]


class OtpProvider(Protocol):
    async def send(self, mobile: str, purpose: OtpPurpose) -> None: ...

    async def verify(self, mobile: str, purpose: OtpPurpose, code: str) -> bool: ...


class OtpUnavailable(AppError):
    status, code, default_message = 503, "OTP_UNAVAILABLE", "SMS verification is not available right now"


class MockOtpProvider:
    """Dev only: nothing is sent and any 4-6 digit code is accepted."""

    _code = re.compile(r"\d{4,6}")

    async def send(self, mobile: str, purpose: OtpPurpose) -> None:
        return None

    async def verify(self, mobile: str, purpose: OtpPurpose, code: str) -> bool:
        return bool(self._code.fullmatch(code))


async def _no_gateway(mobile: str, code: str) -> None:
    raise OtpUnavailable("SMS sending is not set up yet")


class SmsOtpProvider:
    TTL_SEC = 300
    MAX_ATTEMPTS = 5

    def __init__(self, deliver: Callable[[str, str], Awaitable[None]] = _no_gateway) -> None:
        self._deliver = deliver

    @staticmethod
    def _key(mobile: str, purpose: OtpPurpose) -> str:
        return f"otp:{purpose}:{mobile}"

    @staticmethod
    def _digest(mobile: str, code: str) -> str:
        secret = get_settings().JWT_SECRET.encode()
        return hmac.new(secret, f"{mobile}:{code}".encode(), hashlib.sha256).hexdigest()

    async def send(self, mobile: str, purpose: OtpPurpose) -> None:
        code = f"{secrets.randbelow(10**6):06d}"
        key = self._key(mobile, purpose)
        async with get_redis().pipeline(transaction=True) as pipe:
            pipe.delete(key)
            pipe.hset(key, mapping={"digest": self._digest(mobile, code), "attempts": 0})
            pipe.expire(key, self.TTL_SEC)
            await pipe.execute()
        await self._deliver(mobile, code)

    async def verify(self, mobile: str, purpose: OtpPurpose, code: str) -> bool:
        redis = get_redis()
        key = self._key(mobile, purpose)
        digest = await redis.hget(key, "digest")
        if digest is None:
            return False
        if await redis.hincrby(key, "attempts", 1) > self.MAX_ATTEMPTS:
            await redis.delete(key)
            return False
        if hmac.compare_digest(digest, self._digest(mobile, code)):
            await redis.delete(key)  # a code works once
            return True
        return False


def get_otp_provider() -> OtpProvider:
    return MockOtpProvider() if get_settings().OTP_PROVIDER == "mock" else SmsOtpProvider()
