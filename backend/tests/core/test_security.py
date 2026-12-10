"""Passwords, JWTs and the OTP providers."""

from datetime import UTC, datetime, timedelta

import jwt
import pytest

from app.core.config import get_settings
from app.core.errors import Unauthorized
from app.core.security import TokenExpired, create_token, decode_token, hash_password, verify_password
from app.services.otp import MockOtpProvider, OtpUnavailable, SmsOtpProvider, get_otp_provider
from tests.factories import new_mobile


async def test_password_hash_and_verify():
    hashed = await hash_password("secret123")
    assert hashed.startswith("$2") and "secret123" not in hashed
    assert await verify_password("secret123", hashed)
    assert not await verify_password("secret124", hashed)
    assert not await verify_password("x" * 100, hashed)  # over bcrypt's 72 bytes: just False
    assert not await verify_password("secret123", "not-a-hash")


def test_token_round_trip():
    token, _ = create_token(sub=7, aud="player", typ="access", tv=3, ttl=timedelta(minutes=5))
    claims = decode_token(token, aud="player", typ="access")
    assert claims["sub"] == "7" and claims["tv"] == 3


@pytest.mark.parametrize(("aud", "typ"), [("admin", "access"), ("player", "refresh")])
def test_token_wrong_audience_or_type(aud, typ):
    token, _ = create_token(sub=7, aud="player", typ="access", tv=0, ttl=timedelta(minutes=5))
    with pytest.raises(Unauthorized):
        decode_token(token, aud=aud, typ=typ)


def test_expired_and_forged_tokens():
    expired, _ = create_token(sub=7, aud="player", typ="access", tv=0, ttl=timedelta(seconds=-1))
    with pytest.raises(TokenExpired):
        decode_token(expired, aud="player", typ="access")
    now = datetime.now(UTC)
    claims = {"iss": get_settings().JWT_ISSUER, "sub": "7", "aud": "player", "typ": "access", "tv": 0,
              "iat": now, "exp": now + timedelta(minutes=5)}
    forged = jwt.encode(claims, "some-other-secret-that-is-long-enough!!", algorithm="HS256")
    with pytest.raises(Unauthorized):
        decode_token(forged, aud="player", typ="access")


@pytest.mark.parametrize(
    ("code", "ok"), [("1234", True), ("12345", True), ("123456", True), ("123", False), ("1234567", False),
                     ("12a4", False), ("", False)],
)
async def test_mock_otp_accepts_any_4_to_6_digits(code, ok):
    assert await MockOtpProvider().verify("9000000000", "register", code) is ok


def test_dev_and_test_use_the_mock_provider():
    assert isinstance(get_otp_provider(), MockOtpProvider)


async def test_sms_provider_code_works_once_and_per_purpose():
    sent: dict[str, str] = {}

    async def deliver(mobile: str, code: str) -> None:
        sent[mobile] = code

    provider, mobile = SmsOtpProvider(deliver), new_mobile()
    await provider.send(mobile, "register")
    code = sent[mobile]
    assert len(code) == 6 and code.isdigit()
    assert not await provider.verify(mobile, "forgot", code)
    assert not await provider.verify(mobile, "register", "000000" if code != "000000" else "111111")
    assert await provider.verify(mobile, "register", code)
    assert not await provider.verify(mobile, "register", code)


async def test_sms_provider_locks_after_too_many_wrong_codes():
    sent: dict[str, str] = {}

    async def deliver(mobile: str, code: str) -> None:
        sent[mobile] = code

    provider, mobile = SmsOtpProvider(deliver), new_mobile()
    await provider.send(mobile, "forgot")
    wrong = "000000" if sent[mobile] != "000000" else "111111"
    for _ in range(SmsOtpProvider.MAX_ATTEMPTS):
        assert not await provider.verify(mobile, "forgot", wrong)
    assert not await provider.verify(mobile, "forgot", sent[mobile])


async def test_sms_provider_without_gateway_says_unavailable():
    with pytest.raises(OtpUnavailable):
        await SmsOtpProvider().send(new_mobile(), "register")
