from functools import lru_cache
from typing import Annotated, Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

DEFAULT_JWT_SECRET = "change-me-dev-only-secret-at-least-32-chars"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    ENV: Literal["dev", "test", "prod"] = "dev"
    DATABASE_URL: str = "postgresql+asyncpg://colorrush:colorrush@localhost:5442/colorrush"
    TEST_DATABASE_URL: str = "postgresql+asyncpg://colorrush:colorrush@localhost:5442/colorrush_test"
    REDIS_URL: str = "redis://localhost:6390/0"

    JWT_SECRET: str = DEFAULT_JWT_SECRET
    JWT_ACCESS_MIN: int = 15
    JWT_REFRESH_DAYS: int = 30
    JWT_ISSUER: str = "colorrush"
    ADMIN_REFRESH_HOURS: int = 12
    BCRYPT_ROUNDS: int = Field(12, ge=4, le=15)

    # "mock": nothing is sent and any 4-6 digit code passes (dev/test only).
    # "sms": real codes stored in Redis; connect an SMS gateway in app/services/otp.py.
    OTP_PROVIDER: Literal["mock", "sms"] = "mock"

    # Redis pub/sub channels are shared by every Redis db, so each environment (and test slot) gets its own prefix.
    EVENTS_PREFIX: str = "ev"

    # Round engine: one leader (Redis lock) creates, locks and settles rounds. Tests drive it by hand.
    SCHEDULER_ENABLED: bool = True
    SCHEDULER_TICK_SEC: float = 0.5

    ADMIN_SEED_USERNAME: str = "admin"
    ADMIN_SEED_PASSWORD: str = "admin123"

    CORS_ORIGINS: Annotated[list[str], NoDecode] = ["http://localhost:5173"]

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def split_origins(cls, v):
        return [s.strip() for s in v.split(",") if s.strip()] if isinstance(v, str) else v

    @property
    def is_dev(self) -> bool:
        return self.ENV == "dev"

    def check_production_safety(self) -> None:
        """Refuse to boot prod with dev defaults."""
        if self.ENV != "prod":
            return
        problems = []
        if self.JWT_SECRET == DEFAULT_JWT_SECRET or len(self.JWT_SECRET) < 32:
            problems.append("JWT_SECRET must be a unique value of 32+ chars")
        if self.ADMIN_SEED_PASSWORD in ("admin123", "") or len(self.ADMIN_SEED_PASSWORD) < 12:
            problems.append("ADMIN_SEED_PASSWORD must be 12+ chars and not the default")
        if self.OTP_PROVIDER == "mock":
            problems.append("OTP_PROVIDER must not be 'mock' (it accepts any code)")
        if self.BCRYPT_ROUNDS < 10:
            problems.append("BCRYPT_ROUNDS must be 10 or more")
        if problems:
            raise RuntimeError("Unsafe production config: " + "; ".join(problems))


@lru_cache
def get_settings() -> Settings:
    return Settings()
