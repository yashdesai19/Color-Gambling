"""Game settings and site content, owned by Chat 1. Defaults are the same as game.js (a test checks this).

PlayerSettings  what players may see (GET /api/settings, plus roundSec / roundsPerDay)
GameSettings    everything, including the admin-only alert thresholds
SiteContent     CMS texts (GET /api/content)
"""

from decimal import Decimal
from itertools import pairwise
from typing import Annotated, Literal

from pydantic import ConfigDict, Field, StringConstraints, model_validator
from pydantic_core import PydanticCustomError

from app.core.periods import ROUND_SEC, ROUNDS_PER_DAY
from app.schemas.common import ApiModel, AsNumber

RoomId = Literal["sky", "ember", "ocean", "nova"]
ROOM_IDS: tuple[RoomId, ...] = ("sky", "ember", "ocean", "nova")

Rate = Annotated[Decimal, Field(ge=0, lt=1, decimal_places=4), AsNumber]  # 0.02 = 2 %
Multiplier = Annotated[Decimal, Field(ge=0, le=1000, decimal_places=4), AsNumber]
Amount = Annotated[Decimal, Field(ge=0, le=10**12, decimal_places=2), AsNumber]  # coins, 0 allowed
BetAmount = Annotated[Decimal, Field(gt=0, le=10**12, decimal_places=2), AsNumber]


class Room(ApiModel):
    model_config = ConfigDict(extra="forbid")

    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20)]
    enabled: bool = True


def _default_rooms() -> dict[RoomId, Room]:
    return {room: Room(name=room.capitalize()) for room in ROOM_IDS}


class PlayerSettings(ApiModel):
    fee: Rate = Decimal("0.02")
    lock_sec: int = Field(30, gt=0, lt=ROUND_SEC)  # betting closes this many seconds before the result
    daily_bonus: Amount = Decimal(1000)  # also the register bonus
    invite_bonus: Amount = Decimal(200)  # paid to both sides
    sign_base: Amount = Decimal(40)
    sign_step: Amount = Decimal(10)
    sign_max: Amount = Decimal(200)
    free_draws: int = Field(1, ge=0, le=100)  # luck draws per day
    draw_per_bets: int = Field(5, ge=1, le=10_000)  # +1 draw every N bets
    min_bet: BetAmount = Decimal(10)
    max_bet: BetAmount = Decimal(100_000)
    envelope_min: Amount = Decimal(10)
    mult_color: Multiplier = Decimal(2)
    mult_color_half: Multiplier = Decimal("1.5")  # green/red when the result is 0 or 5
    mult_violet: Multiplier = Decimal("4.5")
    mult_number: Multiplier = Decimal(9)
    maintenance: bool = False  # blocks new orders
    vip_levels: list[Amount] = Field(  # lifetime stake needed for V0, V1, ...
        default_factory=lambda: [Decimal(v) for v in (0, 1000, 10_000, 50_000, 200_000, 1_000_000)],
        min_length=1, max_length=20,
    )
    rooms: dict[RoomId, Room] = Field(default_factory=_default_rooms)

    @model_validator(mode="after")
    def _consistent(self) -> "PlayerSettings":
        if self.max_bet < self.min_bet:
            raise PydanticCustomError("settings", "maxBet must be at least minBet")
        if self.vip_levels[0] != 0 or any(b <= a for a, b in pairwise(self.vip_levels)):
            raise PydanticCustomError("settings", "vipLevels must start at 0 and go up")
        if set(self.rooms) != set(ROOM_IDS):
            raise PydanticCustomError("settings", "rooms must be exactly sky, ember, ocean and nova")
        return self


class GameSettings(PlayerSettings):
    alert_big_win: Amount = Decimal(5000)  # flag a single win above this
    alert_bets_per_period: int = Field(20, ge=0, le=10_000)  # flag more bets than this by one user in one period


ADMIN_ONLY_SETTINGS = frozenset({"alert_big_win", "alert_bets_per_period"})


class PublicSettings(PlayerSettings):
    round_sec: int = ROUND_SEC
    rounds_per_day: int = ROUNDS_PER_DAY


Short = Annotated[str, StringConstraints(max_length=200)]
Long = Annotated[str, StringConstraints(max_length=5000)]


class SiteContent(ApiModel):
    welcome_title: Short = "Welcome Back"
    welcome_sub: Short = "Play · Predict · Win coins"
    banner_title: Short = "ColorRush"
    banner_sub: Short = "New round every 3 minutes"
    how_to_extra: Long = ""
    privacy: Long = (
        "We store your mobile number and game history only to run your account. We never sell your data."
    )
    risk: Long = (
        "ColorRush is free-to-play. Coins are virtual, have no monetary value, cannot be purchased and cannot be "
        "withdrawn. Results are random; past results do not predict future rounds."
    )
    support: Short = "Service: 10:00~17:00, Mon~Fri · about 1~5 business days"


class Rtp(ApiModel):
    """Coins returned per coin staked, on average, with fair random results. Above 1 means the coin supply grows."""

    color: float
    violet: float
    number: float


class AdminSettingsOut(ApiModel):
    settings: GameSettings
    defaults: GameSettings
    rtp: Rtp


class AdminContentOut(ApiModel):
    content: SiteContent
    defaults: SiteContent
