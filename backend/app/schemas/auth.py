"""Auth request/response models (/api/auth, /api/admin/auth), owned by Chat 1."""

import re
from typing import Annotated, Literal

from pydantic import AfterValidator, StringConstraints
from pydantic_core import PydanticCustomError

from app.schemas.common import ApiModel


def _mobile(value: str) -> str:
    value = value.strip()
    if not re.fullmatch(r"\d{10}", value):
        raise PydanticCustomError("mobile", "Enter a 10-digit mobile number")
    return value


def _new_password(value: str) -> str:
    if len(value) < 6:
        raise PydanticCustomError("password", "Password must be at least 6 characters")
    if len(value.encode()) > 72:  # bcrypt only uses the first 72 bytes
        raise PydanticCustomError("password", "Password is too long")
    return value


Mobile = Annotated[str, AfterValidator(_mobile)]
NewPassword = Annotated[str, AfterValidator(_new_password)]
AnyPassword = Annotated[str, StringConstraints(min_length=1, max_length=200)]
OtpCode = Annotated[str, StringConstraints(strip_whitespace=True, max_length=10)]


class OtpSendIn(ApiModel):
    mobile: Mobile
    purpose: Literal["register", "forgot"]


class RegisterIn(ApiModel):
    mobile: Mobile
    password: NewPassword
    otp: OtpCode
    invite_code: Annotated[str, StringConstraints(strip_whitespace=True, to_upper=True, max_length=12)] | None = None


class LoginIn(ApiModel):
    mobile: Mobile
    password: AnyPassword


class ForgotIn(ApiModel):
    mobile: Mobile
    otp: OtpCode
    new_password: NewPassword


class RefreshIn(ApiModel):
    refresh_token: Annotated[str, StringConstraints(min_length=1, max_length=2000)]


class TokenPair(ApiModel):
    access_token: str
    refresh_token: str
    expires_in: int  # access token lifetime in seconds


class AdminLoginIn(ApiModel):
    username: Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, min_length=1, max_length=40)]
    password: AnyPassword


class AdminMe(ApiModel):
    id: int
    username: str
    role: str
    role_label: str
    sections: list[str]
    write: bool
