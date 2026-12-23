"""Private entries, independent of project membership. Ends are exclusive."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class PersonalEvent(Base):
    __tablename__ = "personal_events"
    __table_args__ = (
        CheckConstraint("ends_at > starts_at", name="ck_personal_event_interval"),
        Index("ix_personal_events_owner_start", "owner_id", "starts_at"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    owner_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(255))
    note: Mapped[str] = mapped_column(Text)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    all_day: Mapped[bool]
    revision: Mapped[int] = mapped_column(default=1)
