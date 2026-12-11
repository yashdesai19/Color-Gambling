"""Background round scheduler, owned by Chat 1.

Every SCHEDULER_TICK_SEC the process holding the Redis lease ("leader") runs tick(now):
  1. make sure each open room has its current round (seed hash published as round_new),
  2. lock rounds whose betting time is over (round_locked),
  3. settle every finished round, oldest first (result + seed revealed).
Several API processes may run this loop; only the leader acts. A new leader catches up on missed rounds.
"""

import asyncio
import logging
import secrets
from datetime import UTC, datetime

from app.core.config import get_settings
from app.core.redis import get_redis
from app.services import rounds
from app.services.settings import get_game_settings

log = logging.getLogger(__name__)
LEASE_KEY = "scheduler:leader"
LEASE_MS = 10_000
_RENEW = "if redis.call('get', KEYS[1]) == ARGV[1] then return redis.call('pexpire', KEYS[1], ARGV[2]) else return 0 end"
_RELEASE = "if redis.call('get', KEYS[1]) == ARGV[1] then return redis.call('del', KEYS[1]) else return 0 end"


async def tick(now: datetime | None = None) -> None:
    now = now or datetime.now(UTC)
    rules = await get_game_settings()
    for room, cfg in rules.rooms.items():
        if cfg.enabled:
            await rounds.ensure_current_round(room, now)
    await rounds.lock_due(now)
    await rounds.settle_due(now)


class Scheduler:
    def __init__(self) -> None:
        self.token = secrets.token_hex(8)
        self.leader = False
        self._task: asyncio.Task | None = None

    async def try_lead(self) -> bool:
        redis = get_redis()
        if self.leader:
            self.leader = bool(await redis.eval(_RENEW, 1, LEASE_KEY, self.token, LEASE_MS))
        else:
            self.leader = bool(await redis.set(LEASE_KEY, self.token, nx=True, px=LEASE_MS))
        return self.leader

    async def run(self) -> None:
        interval = get_settings().SCHEDULER_TICK_SEC
        while True:
            try:
                if await self.try_lead():
                    await tick()
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("scheduler tick failed")
            await asyncio.sleep(interval)

    def start(self) -> None:
        self._task = asyncio.create_task(self.run(), name="round-scheduler")

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)
        if self.leader:
            await get_redis().eval(_RELEASE, 1, LEASE_KEY, self.token)
            self.leader = False
