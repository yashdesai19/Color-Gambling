"""GET /api/rounds/verify: anyone can check a finished round. Owned by Chat 1 (other /api/rounds paths: Chat 2)."""

from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import select

from app.api.deps import DbSession
from app.core.errors import Conflict, NotFound
from app.models import Round
from app.models.enums import RoundStatus
from app.schemas.common import ApiModel
from app.services import fairness

router = APIRouter(prefix="/api/rounds", tags=["rounds"])


class VerifyOut(ApiModel):
    room: str
    period: str
    status: str
    seed_hash: str
    server_seed: str
    result: int | None
    computed_result: int
    hash_matches: bool
    result_matches: bool | None
    how_to_check: str


@router.get("/verify")
async def verify(
    room: Annotated[str, Query(max_length=20)], period: Annotated[str, Query(max_length=11)], session: DbSession,
) -> VerifyOut:
    """Seed, hash and result of a finished round, plus our own recomputation. Open rounds stay secret (409)."""
    async with session.begin():
        r = await session.scalar(select(Round).where(Round.room == room, Round.period == period))
    if r is None:
        raise NotFound("Round not found")
    if r.status not in (RoundStatus.settled, RoundStatus.void):
        raise Conflict("This round is not finished yet; its seed is revealed after the result", code="NOT_REVEALED")
    computed = fairness.result_for(r.server_seed, r.room, r.period)
    settled = r.status is RoundStatus.settled
    return VerifyOut(
        room=r.room, period=r.period, status=r.status.value, seed_hash=r.seed_hash, server_seed=r.server_seed,
        result=r.result if settled else None, computed_result=computed,
        hash_matches=fairness.seed_hash(r.server_seed) == r.seed_hash,
        result_matches=(r.result == computed) if settled else None,
        how_to_check=f'sha256("{r.server_seed}") must equal seedHash; '
                     f'int(HMAC_SHA256(key="{r.server_seed}", msg="{r.room}:{r.period}"), 16) % 10 is the result.',
    )
