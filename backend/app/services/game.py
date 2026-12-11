"""Game rules, identical to game.js (payoutFor / colorsOf / vipOf; a test checks every case). Owned by Chat 1.

Selections are stored as text: "teal" (green), "amber" (red), "indigo" (violet) or "0".."9".
In JSON a number pick is an integer 0-9, as in the frontend.
"""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from app.core.errors import AppError

COLOR_PICKS = ("teal", "amber", "indigo")
_CENT = Decimal("0.01")


class InvalidSelection(AppError):
    status, code, default_message = 422, "INVALID_SELECTION", "Pick green, red, violet or a number 0-9"


def colors_of(n: int) -> tuple[str, ...]:
    """1,3,7,9 green | 2,4,6,8 red | 0 red+violet | 5 green+violet."""
    if n == 0:
        return ("amber", "indigo")
    if n == 5:
        return ("teal", "indigo")
    return ("teal",) if n % 2 else ("amber",)


def parse_selection(value: str | int) -> str:
    if isinstance(value, bool):
        raise InvalidSelection()
    if isinstance(value, int) and 0 <= value <= 9:
        return str(value)
    if isinstance(value, str) and (value in COLOR_PICKS or (len(value) == 1 and value.isdigit())):
        return value
    raise InvalidSelection()


def selection_out(stored: str) -> str | int:
    """Stored text -> JSON value (number picks become integers)."""
    return int(stored) if stored.isdigit() else stored


@dataclass(frozen=True)
class Multipliers:
    color: Decimal
    color_half: Decimal
    violet: Decimal
    number: Decimal

    @classmethod
    def from_settings(cls, s: Any) -> "Multipliers":
        return cls(s.mult_color, s.mult_color_half, s.mult_violet, s.mult_number)

    def to_json(self) -> dict[str, str]:
        """Snapshot stored on each bet (exact strings, no float)."""
        return {"color": str(self.color), "colorHalf": str(self.color_half), "violet": str(self.violet),
                "number": str(self.number)}

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> "Multipliers":
        return cls(*(Decimal(str(data[k])) for k in ("color", "colorHalf", "violet", "number")))


def multiplier_for(selection: str, result: int, mult: Multipliers) -> Decimal:
    colors = colors_of(result)
    if selection.isdigit():
        return mult.number if int(selection) == result else Decimal(0)
    if selection == "indigo":
        return mult.violet if "indigo" in colors else Decimal(0)
    if selection in colors:
        return mult.color_half if result in (0, 5) else mult.color
    return Decimal(0)


def payout_for(selection: str, amount: Decimal, result: int, fee: Decimal, mult: Multipliers) -> Decimal:
    """Payout on (stake x (1 - fee)), rounded to cents like Math.round(x * 100) / 100."""
    net = Decimal(amount) * (1 - Decimal(fee))
    return (net * multiplier_for(selection, result, mult)).quantize(_CENT, ROUND_HALF_UP)


def vip_of(total_staked: Decimal, levels: list[Decimal]) -> int:
    level = 0
    for i, threshold in enumerate(levels):
        if total_staked >= threshold:
            level = i
    return level
