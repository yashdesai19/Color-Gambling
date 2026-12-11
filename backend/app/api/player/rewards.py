"""Rewards and red envelopes. Owned by Chat 2.

    GET  /api/rewards                daily-bonus timer, sign-in streak, luck-draw chances and records
    POST /api/rewards/daily          daily bonus (409 ALREADY_CLAIMED before 24 h, details.nextAt)
    POST /api/rewards/sign-in        once per IST day; the streak grows on consecutive days
    POST /api/rewards/luck-draw/spin one draw (409 ALREADY_CLAIMED when none are left)
    GET  /api/envelopes              envelopes I created
    POST /api/envelopes              {amount, password}: create one (coins leave my wallet now)
    POST /api/redeem                 {code}: a gift code or someone else's red envelope
"""

from typing import Annotated

from fastapi import APIRouter, Query, status

from app.api.deps import CurrentUser, DbSession
from app.schemas.common import Page, PageParams
from app.schemas.player.rewards import (
    Credited,
    EnvelopeCreated,
    EnvelopeIn,
    EnvelopeOut,
    RedeemIn,
    RedeemOut,
    RewardsOut,
    SignInOut,
    SpinOut,
)
from app.services.player import envelopes, rewards

router = APIRouter(tags=["player: rewards"])


@router.get("/rewards")
async def get_rewards(user: CurrentUser, session: DbSession) -> RewardsOut:
    return await rewards.summary(session, user.id)


@router.post("/rewards/daily")
async def claim_daily(user: CurrentUser, session: DbSession) -> Credited:
    return await rewards.claim_daily(session, user.id)


@router.post("/rewards/sign-in")
async def sign_in(user: CurrentUser, session: DbSession) -> SignInOut:
    return await rewards.sign_in(session, user.id)


@router.post("/rewards/luck-draw/spin")
async def spin(user: CurrentUser, session: DbSession) -> SpinOut:
    return await rewards.spin(session, user.id)


@router.get("/envelopes")
async def list_envelopes(user: CurrentUser, session: DbSession, page: Annotated[PageParams, Query()]) -> Page[EnvelopeOut]:
    return await envelopes.list_envelopes(session, user.id, page)


@router.post("/envelopes", status_code=status.HTTP_201_CREATED)
async def create_envelope(body: EnvelopeIn, user: CurrentUser, session: DbSession) -> EnvelopeCreated:
    return await envelopes.create_envelope(session, user.id, body.amount, body.password)


@router.post("/redeem")
async def redeem(body: RedeemIn, user: CurrentUser, session: DbSession) -> RedeemOut:
    return await envelopes.redeem(session, user.id, body.code)
