"""The logged-in player's profile: GET/PATCH /api/me, POST /api/me/password. Owned by Chat 2."""

from fastapi import APIRouter

from app.api.deps import CurrentUser, DbSession
from app.schemas.auth import TokenPair
from app.schemas.player.me import MeOut, NicknameIn, PasswordChangeIn
from app.services.player import profile

router = APIRouter(tags=["player: profile"])


@router.get("/me")
async def get_me(user: CurrentUser, session: DbSession) -> MeOut:
    return await profile.get_me(session, user.id)


@router.patch("/me")
async def update_me(body: NicknameIn, user: CurrentUser, session: DbSession) -> MeOut:
    """Change the nickname (at most 20 characters; "" shows the mobile number instead)."""
    return await profile.set_nickname(session, user.id, body.nickname)


@router.post("/me/password")
async def change_password(body: PasswordChangeIn, user: CurrentUser, session: DbSession) -> TokenPair:
    """Ends every other session and returns a new pair for this device.
    Wrong current password: 400 WRONG_PASSWORD (5 tries per 15 minutes, then 429)."""
    return await profile.change_password(session, user.id, body.old_password, body.new_password)
