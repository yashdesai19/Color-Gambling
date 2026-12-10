"""Player profile models (/api/me), owned by Chat 2."""

from typing import Annotated

from pydantic import AfterValidator, StringConstraints
from pydantic_core import PydanticCustomError

from app.schemas.auth import AnyPassword, NewPassword
from app.schemas.common import ApiModel, Coins, EpochMs

NICKNAME_MAX = 20


def _printable(value: str) -> str:
    # Blocks control, zero-width and bidi-override characters (they can disguise a name); emoji and scripts are fine.
    if not value.isprintable():
        raise PydanticCustomError("nickname", "Nickname contains characters that are not allowed")
    return value


Nickname = Annotated[str, StringConstraints(strip_whitespace=True, max_length=NICKNAME_MAX), AfterValidator(_printable)]


class MeOut(ApiModel):
    id: int
    mobile: str
    nickname: str
    invite_code: str
    coins: Coins
    total_staked: Coins  # lifetime stake: the frontend derives the VIP level from it with the current settings
    created_at: EpochMs
    last_login_at: EpochMs | None
    last_bonus_at: EpochMs | None


class NicknameIn(ApiModel):
    nickname: Nickname  # "" clears it (the app then shows the mobile number)


class PasswordChangeIn(ApiModel):
    old_password: AnyPassword
    new_password: NewPassword
