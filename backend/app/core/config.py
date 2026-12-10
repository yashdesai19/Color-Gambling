from functools import lru_cache
from typing import Annotated, Literal

from pydantic import field_validator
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
        if problems:
            raise RuntimeError("Unsafe production config: " + "; ".join(problems))


@lru_cache
def get_settings() -> Settings:
    return Settings()
