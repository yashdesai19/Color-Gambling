from datetime import datetime

from sqlalchemy import BigInteger, Boolean, CheckConstraint, Enum, ForeignKey, Index, Integer, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Coins, CreatedAt, Tz
from app.models.enums import Audience, ComplaintStatus, EnvelopeStatus, NoticeType


class Envelope(Base):
    __tablename__ = "envelopes"
    __table_args__ = (CheckConstraint("amount > 0", name="amount_positive"),)
    code: Mapped[str] = mapped_column(String(16), primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    amount: Mapped[Coins]
    status: Mapped[EnvelopeStatus] = mapped_column(Enum(EnvelopeStatus, name="envelope_status"), default=EnvelopeStatus.waiting)
    claimed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)
    claimed_at: Mapped[datetime | None] = mapped_column(Tz)
    created_at: Mapped[CreatedAt]


class GiftCode(Base):
    __tablename__ = "gift_codes"
    __table_args__ = (
        CheckConstraint("amount > 0", name="amount_positive"),
        CheckConstraint("max_uses = 0 OR used_count <= max_uses", name="within_max_uses"),
    )
    code: Mapped[str] = mapped_column(String(16), primary_key=True)
    amount: Mapped[Coins]
    max_uses: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"))  # 0 = unlimited
    used_count: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"))
    expires_at: Mapped[datetime | None] = mapped_column(Tz)
    active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    note: Mapped[str] = mapped_column(String(200), default="", server_default="")
    created_by: Mapped[int | None] = mapped_column(ForeignKey("admins.id"))
    created_at: Mapped[CreatedAt]


class GiftRedemption(Base):
    __tablename__ = "gift_redemptions"
    code: Mapped[str] = mapped_column(ForeignKey("gift_codes.code"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True, index=True)
    amount: Mapped[Coins]
    created_at: Mapped[CreatedAt]


class Complaint(Base):
    __tablename__ = "complaints"
    __table_args__ = (Index("ix_complaints_status_created", "status", "created_at"),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    type: Mapped[str] = mapped_column(String(60))
    out_id: Mapped[str] = mapped_column(String(60), default="", server_default="")
    whatsapp: Mapped[str] = mapped_column(String(20), default="", server_default="")
    description: Mapped[str] = mapped_column(Text)
    status: Mapped[ComplaintStatus] = mapped_column(Enum(ComplaintStatus, name="complaint_status"), default=ComplaintStatus.wait)
    reply: Mapped[str] = mapped_column(Text, default="", server_default="")
    replied_at: Mapped[datetime | None] = mapped_column(Tz)
    replied_by: Mapped[int | None] = mapped_column(ForeignKey("admins.id"))
    created_at: Mapped[CreatedAt]


class Message(Base):
    __tablename__ = "messages"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    audience: Mapped[Audience] = mapped_column(Enum(Audience, name="message_audience"))
    title: Mapped[str] = mapped_column(String(120))
    body: Mapped[str] = mapped_column(Text)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("admins.id"))
    created_at: Mapped[CreatedAt]


class MessageRecipient(Base):
    __tablename__ = "message_recipients"
    message_id: Mapped[int] = mapped_column(ForeignKey("messages.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True, index=True)


class MessageRead(Base):
    __tablename__ = "message_reads"
    message_id: Mapped[int] = mapped_column(ForeignKey("messages.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    read_at: Mapped[CreatedAt]


class Notice(Base):
    __tablename__ = "notices"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    type: Mapped[NoticeType] = mapped_column(Enum(NoticeType, name="notice_type"))
    title: Mapped[str] = mapped_column(String(120))
    body: Mapped[str] = mapped_column(Text, default="", server_default="")
    start_at: Mapped[datetime | None] = mapped_column(Tz)
    end_at: Mapped[datetime | None] = mapped_column(Tz)
    active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    created_at: Mapped[CreatedAt]


class NoticeSeen(Base):
    __tablename__ = "notice_seen"
    notice_id: Mapped[int] = mapped_column(ForeignKey("notices.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
