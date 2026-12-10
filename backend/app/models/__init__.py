"""Import every model so Base.metadata is complete (Alembic autogenerate relies on this)."""
from app.models.admin import Admin, AuditLog, ContentRow, SettingRow
from app.models.base import Base
from app.models.game import Bet, DevOverride, Round
from app.models.ledger import LedgerEntry
from app.models.social import (
    Complaint,
    Envelope,
    GiftCode,
    GiftRedemption,
    Message,
    MessageRead,
    MessageRecipient,
    Notice,
    NoticeSeen,
)
from app.models.user import LuckDraw, RefreshToken, SignIn, User, UserLogin, Wallet

__all__ = [
    "Admin",
    "AuditLog",
    "Base",
    "Bet",
    "Complaint",
    "ContentRow",
    "DevOverride",
    "Envelope",
    "GiftCode",
    "GiftRedemption",
    "LedgerEntry",
    "LuckDraw",
    "Message",
    "MessageRead",
    "MessageRecipient",
    "Notice",
    "NoticeSeen",
    "RefreshToken",
    "Round",
    "SettingRow",
    "SignIn",
    "User",
    "UserLogin",
    "Wallet",
]
