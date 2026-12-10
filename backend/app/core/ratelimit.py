"""Rate limits and failed-login counters in Redis (fixed windows), owned by Chat 1."""

from app.core.errors import RateLimited
from app.core.redis import get_redis


async def hit(key: str, limit: int, window_sec: int, *, message: str | None = None) -> None:
    """Count one request for `key`; raise RateLimited when more than `limit` happen within `window_sec`."""
    count = await _incr(f"rl:{key}", window_sec)
    if count > limit:
        await _raise(f"rl:{key}", message)


async def check_failures(key: str, limit: int, *, message: str | None = None) -> None:
    """Call before checking a password: raise RateLimited once `key` has `limit` recorded failures."""
    if int(await get_redis().get(f"fail:{key}") or 0) >= limit:
        await _raise(f"fail:{key}", message)


async def record_failure(key: str, window_sec: int) -> None:
    await _incr(f"fail:{key}", window_sec)


async def clear_failures(key: str) -> None:
    await get_redis().delete(f"fail:{key}")


async def _incr(rkey: str, window_sec: int) -> int:
    async with get_redis().pipeline(transaction=True) as pipe:
        pipe.incr(rkey)
        pipe.expire(rkey, window_sec, nx=True)
        count, _ = await pipe.execute()
    return int(count)


async def _raise(rkey: str, message: str | None) -> None:
    retry = max(int(await get_redis().ttl(rkey)), 1)
    raise RateLimited(message or f"Too many attempts. Try again in {retry} seconds.", details={"retryAfter": retry})
