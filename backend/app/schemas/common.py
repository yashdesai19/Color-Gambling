"""Shared API building blocks, owned by Chat 1 (see WORKSPLIT.md, "API conventions").

Every request/response model in app/schemas/** inherits ApiModel, so JSON keys are camelCase
(createdAt, lockSec, minBet: the names the frontend already uses).
"""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer
from pydantic.alias_generators import to_camel

_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


class ApiModel(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        validate_by_name=True,
        validate_by_alias=True,
        serialize_by_alias=True,
        from_attributes=True,
    )


def to_ms(value: datetime) -> int:
    """Timezone-aware datetime -> integer epoch milliseconds (exact, no float rounding)."""
    return (value - _EPOCH) // timedelta(milliseconds=1)


def from_ms(ms: int) -> datetime:
    return _EPOCH + timedelta(milliseconds=ms)


# Timestamps travel as integer epoch milliseconds (UTC), like Date.now() in the frontend.
# Requests may send epoch ms as well: Pydantic reads integers above 2e10 as milliseconds.
EpochMs = Annotated[datetime, PlainSerializer(to_ms, return_type=int, when_used="json")]

# Coins travel as JSON numbers with at most 2 decimals; the server does all maths in Decimal.
AsNumber = PlainSerializer(float, return_type=float, when_used="json")
Coins = Annotated[Decimal, Field(max_digits=18, decimal_places=2), AsNumber]
PositiveCoins = Annotated[Decimal, Field(gt=0, max_digits=18, decimal_places=2), AsNumber]


class Page[T](ApiModel):
    """Paginated list: {"items": [...], "total": 123, "page": 1, "size": 25}."""

    items: list[T]
    total: int
    page: int
    size: int


class PageParams(ApiModel):
    """List query params ?page=1&size=25 (size 1-100). Use as `Annotated[PageParams, Query()]`."""

    page: int = Field(1, ge=1)
    size: int = Field(25, ge=1, le=100)

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.size
