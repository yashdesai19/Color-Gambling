"""Daily bonus, sign-in, luck draw, red envelopes and gift codes for players. Owned by Chat 2.

Every response that changes coins carries the new balance as `coins`.
"""

from typing import Annotated, Literal

from pydantic import StringConstraints

from app.models.enums import EnvelopeStatus
from app.schemas.auth import AnyPassword
from app.schemas.common import ApiModel, Coins, EpochMs, PositiveCoins


class SignState(ApiModel):
    days: int  # current streak (0 if broken)
    last: EpochMs | None  # last sign-in
    today: Coins  # reward received today (0 if not signed in today)
    total: Coins  # all sign-in rewards ever
    signed_today: bool


class DrawRecord(ApiModel):
    prize: Coins
    at: EpochMs


class LuckDrawState(ApiModel):
    chances: int  # draws left today
    total: Coins  # all prizes ever
    records: list[DrawRecord]  # latest 30


class RewardsOut(ApiModel):
    next_bonus_at: EpochMs | None  # null = the daily bonus can be claimed now
    sign: SignState
    luck_draw: LuckDrawState


class Credited(ApiModel):
    amount: Coins
    coins: Coins


class SignInOut(Credited):
    days: int


class SpinOut(Credited):
    prize: Coins


class EnvelopeIn(ApiModel):
    amount: PositiveCoins
    password: AnyPassword  # the player's login password, as in the mock


class EnvelopeOut(ApiModel):
    code: str
    amount: Coins
    status: EnvelopeStatus
    claimed_by: str | None  # masked mobile, e.g. ****1234
    claimed_at: EpochMs | None
    at: EpochMs


class EnvelopeCreated(EnvelopeOut):
    coins: Coins


Code = Annotated[str, StringConstraints(strip_whitespace=True, to_upper=True, min_length=1, max_length=16)]


class RedeemIn(ApiModel):
    code: Code


class RedeemOut(Credited):
    kind: Literal["gift", "envelope"]
