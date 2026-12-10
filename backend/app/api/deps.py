"""Request dependencies for every route, owned by Chat 1. See WORKSPLIT.md, "Core functions".

    session: DbSession                       one DB session per request (open your own `async with session.begin():`)
    user: CurrentUser                        logged-in player (401/403 otherwise)
    admin: CurrentAdmin                      logged-in admin
    admin: Annotated[Admin, require(Section.users, write=True)]   admin allowed to change that section
    client: Client                           caller's IP and user agent
"""

from typing import Annotated, Any

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session, get_sessionmaker
from app.core.errors import Forbidden, Unauthorized
from app.core.security import AccountDisabled, Audience, decode_token
from app.models import Admin, User
from app.permissions import Section, can
from app.services.auth import SESSION_ENDED, ClientInfo

DbSession = Annotated[AsyncSession, Depends(get_session)]

_bearer = HTTPBearer(auto_error=False, description="accessToken from /api/auth/login or /api/admin/auth/login")
_Credentials = Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)]


async def _load(model: type[User] | type[Admin], credentials: HTTPAuthorizationCredentials | None, aud: Audience):
    if credentials is None:
        raise Unauthorized()
    claims = decode_token(credentials.credentials, aud=aud, typ="access")
    # Separate short session: the route's own DbSession stays unused, so it can start `async with session.begin()`.
    async with get_sessionmaker()() as session, session.begin():
        principal = await session.get(model, int(claims["sub"]))
    if principal is None or principal.token_version != claims["tv"]:
        raise Unauthorized(SESSION_ENDED)
    return principal


async def current_user(credentials: _Credentials) -> User:
    """The logged-in player as a detached snapshot. To change the row, load it again in your own transaction."""
    user = await _load(User, credentials, "player")
    if user.deleted_at is not None:
        raise Unauthorized(SESSION_ENDED)
    if user.disabled:
        raise AccountDisabled()
    return user


async def current_admin(credentials: _Credentials) -> Admin:
    admin = await _load(Admin, credentials, "admin")
    if not admin.active:
        raise AccountDisabled("This admin account is disabled")
    return admin


CurrentUser = Annotated[User, Depends(current_user)]
CurrentAdmin = Annotated[Admin, Depends(current_admin)]


def require(section: Section, *, write: bool = False) -> Any:
    """Admin guard: `admin: Annotated[Admin, require(Section.users, write=True)]`. Viewers can never write."""

    async def guard(admin: CurrentAdmin) -> Admin:
        if not can(admin.role, section, write=write):
            raise Forbidden()
        return admin

    return Depends(guard)


def client_info(request: Request) -> ClientInfo:
    return ClientInfo(
        ip=request.client.host if request.client else "",
        user_agent=request.headers.get("user-agent", "")[:300],
    )


Client = Annotated[ClientInfo, Depends(client_info)]
