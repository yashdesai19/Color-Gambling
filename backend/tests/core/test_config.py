import pytest

from app.core.config import Settings


def test_prod_refuses_default_secrets():
    s = Settings(ENV="prod", _env_file=None)
    with pytest.raises(RuntimeError, match="Unsafe production config"):
        s.check_production_safety()


def test_prod_accepts_strong_config():
    s = Settings(
        ENV="prod", JWT_SECRET="x" * 40, ADMIN_SEED_PASSWORD="a-strong-password!", OTP_PROVIDER="sms",
        BCRYPT_ROUNDS=12, _env_file=None,
    )
    s.check_production_safety()


def test_prod_refuses_mock_otp():
    s = Settings(ENV="prod", JWT_SECRET="x" * 40, ADMIN_SEED_PASSWORD="a-strong-password!", _env_file=None)
    with pytest.raises(RuntimeError, match="OTP_PROVIDER"):
        s.check_production_safety()


def test_cors_origins_from_comma_string():
    s = Settings(CORS_ORIGINS="http://a.com, http://b.com", _env_file=None)
    assert s.CORS_ORIGINS == ["http://a.com", "http://b.com"]
