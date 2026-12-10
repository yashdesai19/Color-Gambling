"""Complaints and suggestions (/api/complaints), owned by Chat 2."""

import re
from typing import Annotated, Literal

from pydantic import AfterValidator, StringConstraints
from pydantic_core import PydanticCustomError

from app.models.enums import ComplaintStatus
from app.schemas.common import ApiModel, EpochMs

ComplaintType = Literal["Suggestion", "Order issue", "Account issue", "Other"]  # the choices in AddComplaint


def _whatsapp(value: str) -> str:
    if value and not re.fullmatch(r"\+?[0-9][0-9 -]{5,18}", value):
        raise PydanticCustomError("whatsapp", "Enter a valid WhatsApp number")
    return value


class ComplaintIn(ApiModel):
    type: ComplaintType
    out_id: Annotated[str, StringConstraints(strip_whitespace=True, max_length=60)] = ""  # order period, optional
    whatsapp: Annotated[str, StringConstraints(strip_whitespace=True, max_length=20), AfterValidator(_whatsapp)] = ""
    description: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=2000)]


class ComplaintOut(ApiModel):
    id: int
    type: str
    out_id: str
    whatsapp: str
    description: str
    status: ComplaintStatus  # "wait" until support completes it
    reply: str
    created_at: EpochMs
    replied_at: EpochMs | None
