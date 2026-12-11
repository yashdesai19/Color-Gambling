"""Bets, orders and round results for players. Owned by Chat 2."""

from typing import Annotated, Literal

from pydantic import Field

from app.models.enums import BetStatus
from app.schemas.common import ApiModel, Coins, EpochMs, PositiveCoins

RoomId = Literal["sky", "ember", "ocean", "nova"]
Selection = Literal["teal", "amber", "indigo"] | Annotated[int, Field(ge=0, le=9)]


class BetIn(ApiModel):
    room: RoomId
    period: Annotated[str, Field(pattern=r"^[0-9]{11}$")] | None = None  # the round the player saw; stale = 409
    selection: Selection
    amount: PositiveCoins


class BetOut(ApiModel):
    id: int
    room: str
    period: str
    selection: str | int
    amount: Coins
    fee: Coins  # amount x fee rate saved on the bet
    status: BetStatus
    result: int | None
    payout: Coins
    ends_at: EpochMs
    created_at: EpochMs
    settled_at: EpochMs | None


class BetPlaced(ApiModel):
    bet: BetOut
    coins: Coins


class ResultRow(ApiModel):
    room: str
    period: str
    status: str  # settled | void
    result: int | None
    colors: list[str] | None
