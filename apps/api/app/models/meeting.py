"""Project meetings specialize the existing revisioned document identity."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class Meeting(Base):
    __tablename__ = "meetings"
    __table_args__ = (
        CheckConstraint(
            "status IN ('held','planned','cancelled')", name="ck_meeting_status"
        ),
        CheckConstraint(
            "visibility IN ('project','selected')", name="ck_meeting_visibility"
        ),
        CheckConstraint(
            "time_precision IN ('date','datetime')", name="ck_meeting_precision"
        ),
    )
    document_id: Mapped[UUID] = mapped_column(
        Uuid(),
        ForeignKey("research_documents.id", ondelete="RESTRICT"),
        primary_key=True,
    )
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    visibility: Mapped[str] = mapped_column(String(16), nullable=False)
    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    time_precision: Mapped[str] = mapped_column(String(16), nullable=False)
    time_zone: Mapped[str] = mapped_column(String(64), nullable=False)
    booking: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
    previous_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("meetings.document_id"), index=True
    )
    create_digest: Mapped[str] = mapped_column(String(64), nullable=False)


class MeetingAgenda(Base):
    """A new row only when the agenda changes. Materials always require live ACL checks."""

    __tablename__ = "meeting_agendas"
    meeting_id: Mapped[UUID] = mapped_column(
        ForeignKey("meetings.document_id", ondelete="CASCADE"), primary_key=True
    )
    revision: Mapped[int] = mapped_column(primary_key=True)
    content: Mapped[dict] = mapped_column(JSON)


class MeetingParticipant(Base):
    __tablename__ = "meeting_participants"
    __table_args__ = (
        UniqueConstraint("meeting_id", "user_id", name="uq_meeting_participant_user"),
    )
    id: Mapped[UUID] = mapped_column(
        primary_key=True, server_default=func.uuid_generate_v7()
    )
    meeting_id: Mapped[UUID] = mapped_column(
        ForeignKey("meetings.document_id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    person_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("project_people.id", ondelete="RESTRICT"), index=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    organization: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    attendance: Mapped[str] = mapped_column(String(16), nullable=False)
    # Checked by the server, never supplied by a meeting editor or MCP client.
    attendance_only: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    position: Mapped[int] = mapped_column(nullable=False, default=0)


class MeetingAccess(Base):
    __tablename__ = "meeting_access"
    meeting_id: Mapped[UUID] = mapped_column(
        ForeignKey("meetings.document_id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    role: Mapped[str] = mapped_column(String(16), nullable=False)


class MeetingComment(Base):
    __tablename__ = "meeting_comments"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('comment','review','private')", name="ck_meeting_comment_kind"
        ),
    )
    kind: Mapped[str] = mapped_column(String(16), server_default="comment")
    reply_to: Mapped[UUID | None] = mapped_column(ForeignKey("meeting_comments.id"))
    id: Mapped[UUID] = mapped_column(primary_key=True)
    meeting_id: Mapped[UUID] = mapped_column(
        ForeignKey("meetings.document_id", ondelete="RESTRICT"), index=True
    )
    author_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    body: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class MeetingWorkLink(Base):
    __tablename__ = "meeting_work_links"
    meeting_id: Mapped[UUID] = mapped_column(
        ForeignKey("meetings.document_id", ondelete="RESTRICT"), primary_key=True
    )
    task_id: Mapped[UUID] = mapped_column(
        ForeignKey("project_work.task_id", ondelete="RESTRICT"), primary_key=True
    )
    relation: Mapped[str] = mapped_column(String(16), nullable=False)
    source_revision: Mapped[int] = mapped_column(nullable=False)
    created_by_user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class MeetingActionBatch(Base):
    __tablename__ = "meeting_action_batches"
    id: Mapped[UUID] = mapped_column(primary_key=True)
    meeting_id: Mapped[UUID] = mapped_column(
        ForeignKey("meetings.document_id", ondelete="RESTRICT"), index=True
    )
    actor_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    digest: Mapped[str] = mapped_column(String(64), nullable=False)


class MeetingConversation(Base):
    """Private drafting history. Publishing minutes is a separate operation."""

    __tablename__ = "meeting_conversations"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)
    project_id: Mapped[UUID] = mapped_column(ForeignKey("projects.id"), index=True)
    meeting_id: Mapped[UUID | None] = mapped_column(ForeignKey("meetings.document_id"))
    title: Mapped[str] = mapped_column(String(120))
    turns: Mapped[list[dict]] = mapped_column(JSON)
    proposal: Mapped[dict | None] = mapped_column(JSON)
    updated_at: Mapped[datetime] = mapped_column(
        default=datetime.now, onupdate=datetime.now
    )


class MeetingAsset(Base):
    """Immutable bytes, scoped to the source meeting even after unlinking."""

    __tablename__ = "meeting_assets"
    __table_args__ = (
        CheckConstraint(
            "audience IN ('invited','meeting','selected')",
            name="ck_meeting_asset_audience",
        ),
        CheckConstraint("kind IN ('file','document')", name="ck_meeting_asset_kind"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True)
    meeting_id: Mapped[UUID] = mapped_column(
        ForeignKey("meetings.document_id"), index=True
    )
    author_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)
    blob_id: Mapped[UUID] = mapped_column(ForeignKey("research_file_blobs.id"))
    filename: Mapped[str] = mapped_column(String(512))
    kind: Mapped[str] = mapped_column(String(12))
    audience: Mapped[str] = mapped_column(String(12))
    recipients: Mapped[list[str]] = mapped_column(JSON)
    linked: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
