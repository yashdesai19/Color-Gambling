from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Enum,
    ForeignKey,
    Index,
    Numeric,
    SmallInteger,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Coins, CreatedAt, Tz
from app.models.enums import BetStatus, RoundStatus


class Round(Base):
    __tablename__ = "rounds"
    __table_args__ = (
        UniqueConstraint("room", "period", name="uq_rounds_room_period"),
        Index("ix_rounds_status_ends", "status", "ends_at"),
        CheckConstraint("result IS NULL OR (result BETWEEN 0 AND 9)", name="result_digit"),
    )
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    room: Mapped[str] = mapped_column(String(20))
    period: Mapped[str] = mapped_column(String(11))  # YYYYMMDD + NNN
    starts_at: Mapped[datetime] = mapped_column(Tz)
    ends_at: Mapped[datetime] = mapped_column(Tz)
    lock_at: Mapped[datetime] = mapped_column(Tz)
    status: Mapped[RoundStatus] = mapped_column(Enum(RoundStatus, name="round_status"), default=RoundStatus.open)
    seed_hash: Mapped[str] = mapped_column(String(64))
    server_seed: Mapped[str] = mapped_column(String(64))  # never exposed before settle/void
    result: Mapped[int | None] = mapped_column(SmallInteger)
    forced: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    settled_at: Mapped[datetime | None] = mapped_column(Tz)
    created_at: Mapped[CreatedAt]


class Bet(Base):
    __tablename__ = "bets"
    __table_args__ = (
        Index("ix_bets_user_created", "user_id", "created_at"),
        Index("ix_bets_round_status", "round_id", "status"),
        CheckConstraint("amount > 0", name="amount_positive"),
    )
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    round_id: Mapped[int] = mapped_column(ForeignKey("rounds.id"))
    room: Mapped[str] = mapped_column(String(20))
    period: Mapped[str] = mapped_column(String(11), index=True)
    selection: Mapped[str] = mapped_column(String(6))  # teal|amber|indigo|0..9
    amount: Mapped[Coins]
    fee_rate: Mapped[Decimal] = mapped_column(Numeric(6, 4))  # snapshot at bet time
    mult: Mapped[dict] = mapped_column(JSONB)  # multipliers snapshot at bet time
    status: Mapped[BetStatus] = mapped_column(Enum(BetStatus, name="bet_status"), default=BetStatus.pending)
    result: Mapped[int | None] = mapped_column(SmallInteger)
    payout: Mapped[Coins] = mapped_column(default=Decimal(0), server_default=text("0"))
    void_reason: Mapped[str] = mapped_column(String(100), default="", server_default="")
    created_at: Mapped[CreatedAt]
    settled_at: Mapped[datetime | None] = mapped_column(Tz)


class DevOverride(Base):
    """Read ONLY when ENV=dev. Production code paths never query this table."""

    __tablename__ = "dev_overrides"
    __table_args__ = (CheckConstraint("result BETWEEN 0 AND 9", name="result_digit"),)
    room: Mapped[str] = mapped_column(String(20), primary_key=True)
    period: Mapped[str] = mapped_column(String(11), primary_key=True)
    result: Mapped[int] = mapped_column(SmallInteger)
    created_at: Mapped[CreatedAt]
