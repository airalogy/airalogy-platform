"""Lightweight coordination is a specialization of ResearchTask, not a second TODO.

ResearchTask owns identity, project, title, goal, state and revision. This table
contains only planning fields; an automation Run remains a separate execution.
ResearchEvent is the immutable history/discussion/decision ledger for both.
"""

from datetime import date, datetime
from uuid import UUID

from sqlalchemy import (
    JSON,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class WorkCounter(Base):
    """High-water mark survives removal of an individual task."""

    __tablename__ = "project_work_counters"
    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True
    )
    last_number: Mapped[int]


class ProjectWork(Base):
    __tablename__ = "project_work"

    task_id: Mapped[UUID] = mapped_column(
        ForeignKey("research_tasks.id", ondelete="CASCADE"), primary_key=True
    )
    kind: Mapped[str] = mapped_column(String(24), nullable=False)
    priority: Mapped[str] = mapped_column(String(16), nullable=False)
    assignee_user_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    collaborator_ids: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    assignee_person_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("project_people.id", ondelete="RESTRICT"), index=True
    )
    collaborator_person_ids: Mapped[list] = mapped_column(
        JSON, nullable=False, default=list
    )
    people_snapshot: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    deadline_note: Mapped[str] = mapped_column(String(1000), nullable=False, default="")
    plan_week: Mapped[date | None]
    long_term: Mapped[bool] = mapped_column(default=False, server_default="false")
    planned_start: Mapped[date | None] = mapped_column(Date)
    planned_end: Mapped[date | None] = mapped_column(Date)
    blocker: Mapped[str] = mapped_column(Text, nullable=False, default="")
    next_step: Mapped[str] = mapped_column(Text, nullable=False, default="")
    next_work_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("research_tasks.id", ondelete="SET NULL")
    )
    planned_protocol: Mapped[dict | None] = mapped_column(JSON)
    dependency_ids: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    evidence: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    create_digest: Mapped[str] = mapped_column(String(64), nullable=False)


class PlannedRecord(Base):
    __tablename__ = "project_planned_records"
    __table_args__ = (
        ForeignKeyConstraint(
            ["record_id", "record_version"],
            ["records.id", "records.version"],
            ondelete="CASCADE",
        ),
    )
    record_version: Mapped[int] = mapped_column(default=1)
    task_id: Mapped[UUID] = mapped_column(
        ForeignKey("project_work.task_id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), primary_key=True)
    draft_key: Mapped[str] = mapped_column(String(128), primary_key=True)
    record_id: Mapped[UUID] = mapped_column(unique=True)
    digest: Mapped[str] = mapped_column(String(64))


class RecordingDraft(Base):
    __tablename__ = "recording_drafts"
    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    protocol_id: Mapped[UUID] = mapped_column(
        ForeignKey("protocols.id", ondelete="CASCADE"), primary_key=True
    )
    draft_key: Mapped[str] = mapped_column(String(128), primary_key=True)
    revision: Mapped[int]
    content: Mapped[dict | None] = mapped_column(JSON)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
