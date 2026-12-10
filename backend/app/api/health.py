import logging
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.db import get_session
from app.core.redis import get_redis

log = logging.getLogger(__name__)
router = APIRouter(tags=["health"])


@router.get("/api/health")
async def health(session: Annotated[AsyncSession, Depends(get_session)]):
    db_ok = redis_ok = False
    try:
        db_ok = (await session.execute(text("SELECT 1"))).scalar() == 1
    except (SQLAlchemyError, OSError):
        log.exception("health: database check failed")
    try:
        redis_ok = bool(await get_redis().ping())
    except (RedisError, OSError):
        log.exception("health: redis check failed")
    return {
        "status": "ok" if db_ok and redis_ok else "degraded",
        "env": get_settings().ENV,
        "db": db_ok,
        "redis": redis_ok,
        "time": datetime.now(UTC).isoformat(),
    }
