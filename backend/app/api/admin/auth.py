"""Admin auth (/api/admin/auth/...) and the current admin (/api/admin/me), owned by Chat 1."""

from fastapi import APIRouter, status

from app.api.deps import Client, CurrentAdmin, DbSession
from app.permissions import ROLES
from app.schemas.auth import AdminLoginIn, AdminMe, RefreshIn, TokenPair
from app.services import auth as svc

router = APIRouter(tags=["admin auth"])


@router.post("/auth/login")
async def login(body: AdminLoginIn, session: DbSession, client: Client) -> TokenPair:
    return await svc.admin_login(session, username=body.username, password=body.password, client=client)


@router.post("/auth/refresh")
async def refresh(body: RefreshIn, session: DbSession) -> TokenPair:
    return await svc.rotate(session, body.refresh_token, "admin")


@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(body: RefreshIn, session: DbSession) -> None:
    await svc.logout(session, body.refresh_token, "admin")


@router.get("/me")
async def me(admin: CurrentAdmin) -> AdminMe:
    """Who is logged in, and which admin sections they may see (`write` = may change things)."""
    role = ROLES[admin.role]
    return AdminMe(
        id=admin.id, username=admin.username, role=admin.role.value, role_label=role.label,
        sections=[s.value for s in role.sections], write=role.write,
    )
