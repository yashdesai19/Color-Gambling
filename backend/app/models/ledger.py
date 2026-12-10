from sqlalchemy import BigInteger, Enum, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Coins, CreatedAt
from app.models.enums import LedgerType


class LedgerEntry(Base):
    """Append-only. UPDATE/DELETE are blocked by a DB trigger (see migration)."""

    __tablename__ = "ledger"
    __table_args__ = (
        Index("ix_ledger_user_created", "user_id", "created_at"),
        Index("ix_ledger_type_created", "type", "created_at"),
    )
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    type: Mapped[LedgerType] = mapped_column(Enum(LedgerType, name="ledger_type"))
    delta: Mapped[Coins]
    balance_after: Mapped[Coins]
    ref: Mapped[str] = mapped_column(String(200), default="", server_default="")
    admin_id: Mapped[int | None] = mapped_column(ForeignKey("admins.id"))
    created_at: Mapped[CreatedAt]
