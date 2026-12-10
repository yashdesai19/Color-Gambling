"""Player auth endpoints (/api/auth/...), owned by Chat 1. Contract: WORKSPLIT.md, "Auth endpoints"."""

from fastapi import APIRouter, status

from app.api.deps import Client, DbSession
from app.schemas.auth import ForgotIn, LoginIn, OtpSendIn, RefreshIn, RegisterIn, TokenPair
from app.services import auth as svc

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/otp/send", status_code=status.HTTP_204_NO_CONTENT)
async def send_otp(body: OtpSendIn, session: DbSession, client: Client) -> None:
    """Dev (OTP_PROVIDER=mock): nothing is sent and any 4-6 digit code passes."""
    await svc.send_otp(session, mobile=body.mobile, purpose=body.purpose, client=client)


@router.post("/register", status_code=status.HTTP_201_CREATED)
async def register(body: RegisterIn, session: DbSession, client: Client) -> TokenPair:
    return await svc.register(
        session, mobile=body.mobile, password=body.password, otp=body.otp, invite_code=body.invite_code or None,
        client=client,
    )


@router.post("/login")
async def login(body: LoginIn, session: DbSession, client: Client) -> TokenPair:
    return await svc.login(session, mobile=body.mobile, password=body.password, client=client)


@router.post("/forgot", status_code=status.HTTP_204_NO_CONTENT)
async def forgot(body: ForgotIn, session: DbSession) -> None:
    await svc.reset_password(session, mobile=body.mobile, otp=body.otp, new_password=body.new_password)


@router.post("/refresh")
async def refresh(body: RefreshIn, session: DbSession) -> TokenPair:
    """Returns a new pair; the old refresh token stops working. Call it one at a time (see WORKSPLIT.md)."""
    return await svc.rotate(session, body.refresh_token, "player")


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(body: RefreshIn, session: DbSession) -> None:
    await svc.logout(session, body.refresh_token, "player")
