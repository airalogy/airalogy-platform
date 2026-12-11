from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class MeetingRoom(Base):
    __tablename__ = "meeting_room_directory"
    __table_args__ = (UniqueConstraint("lab_id", "name"),)
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    lab_id: Mapped[UUID] = mapped_column(ForeignKey("labs.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(100))
    address: Mapped[str] = mapped_column(String(180))
    capacity: Mapped[int | None]
    active: Mapped[bool] = mapped_column(default=True)


class RoomReservation(Base):
    __tablename__ = "meeting_room_reservations"
    __table_args__ = (
        CheckConstraint("ends_at > starts_at"),
        CheckConstraint(
            "(project_meeting_id IS NOT NULL AND project_meeting_id = meeting_id AND space_id IS NULL) OR (space_id IS NOT NULL AND space_id = meeting_id AND project_meeting_id IS NULL)"
        ),
    )
    meeting_id: Mapped[UUID] = mapped_column(primary_key=True)
    project_meeting_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("meetings.document_id", ondelete="CASCADE")
    )
    space_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("meeting_spaces.id", ondelete="CASCADE")
    )
    room_id: Mapped[UUID] = mapped_column(
        ForeignKey("meeting_room_directory.id", ondelete="CASCADE")
    )
    owner_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
