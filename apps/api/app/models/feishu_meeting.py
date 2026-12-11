from datetime import datetime
from uuid import UUID

from sqlalchemy import JSON, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class FeishuConnection(Base):
    __tablename__ = "feishu_meeting_connections"
    lab_id: Mapped[UUID] = mapped_column(ForeignKey("labs.id"), primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), primary_key=True)
    state_hash: Mapped[str | None] = mapped_column(String(64))
    state_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    token_ciphertext: Mapped[str | None] = mapped_column(Text)
    subject: Mapped[str | None] = mapped_column(String(255))
    account_name: Mapped[str | None] = mapped_column(String(255))
    tenant: Mapped[str | None] = mapped_column(String(255))


class FeishuEvent(Base):
    __tablename__ = "feishu_meeting_events"
    meeting_id: Mapped[UUID] = mapped_column(primary_key=True)
    subject: Mapped[str] = mapped_column(String(255))
    creation: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
    calendar: Mapped[str] = mapped_column(String(512))
    event: Mapped[str | None] = mapped_column(String(512))
    fingerprint: Mapped[str | None] = mapped_column(String(64))
    join_url: Mapped[str | None] = mapped_column(Text)
    state: Mapped[str] = mapped_column(String(32))
    checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
