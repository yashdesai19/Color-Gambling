
from sqlalchemy import BigInteger, Boolean, Enum, ForeignKey, Integer, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, CreatedAt
from app.models.enums import AdminRole


class Admin(Base):
    __tablename__ = "admins"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    username: Mapped[str] = mapped_column(String(20), unique=True)
    password_hash: Mapped[str] = mapped_column(String(100))
    role: Mapped[AdminRole] = mapped_column(Enum(AdminRole, name="admin_role"))
    active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    token_version: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"))
    created_at: Mapped[CreatedAt]


class AuditLog(Base):
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    admin_id: Mapped[int | None] = mapped_column(ForeignKey("admins.id"), index=True)
    action: Mapped[str] = mapped_column(String(200))
    target: Mapped[str] = mapped_column(String(100), default="", server_default="")
    details: Mapped[dict] = mapped_column(JSONB, default=dict, server_default=text("'{}'"))
    ip: Mapped[str] = mapped_column(String(45), default="", server_default="")
    created_at: Mapped[CreatedAt]


class SettingRow(Base):
    __tablename__ = "settings"
    key: Mapped[str] = mapped_column(String(40), primary_key=True)
    value: Mapped[dict | list | int | float | bool | str] = mapped_column(JSONB)
    updated_by: Mapped[int | None] = mapped_column(ForeignKey("admins.id"))
    updated_at: Mapped[CreatedAt]


class ContentRow(Base):
    __tablename__ = "content"
    key: Mapped[str] = mapped_column(String(40), primary_key=True)
    value: Mapped[str] = mapped_column(Text)
    updated_by: Mapped[int | None] = mapped_column(ForeignKey("admins.id"))
    updated_at: Mapped[CreatedAt]
