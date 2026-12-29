"""Shared visibility and ordering for the document browser and project questions."""

from sqlalchemy import and_, or_, select

from app.models.meeting import Meeting
from app.models.research_document import ResearchDocument
from app.models.research_log import ResearchLogEntry, ResearchLogScope
from app.services.meetings import meeting_read_condition


def project_location(project_ids):
    return and_(
        ResearchLogEntry.scope_type == ResearchLogScope.PROJECT,
        ResearchLogEntry.project_id.in_(project_ids),
    )


def visible_documents(locations, user_id, *, include_meetings=False):
    """Locations must already be authorized for log.read by the caller."""
    query = (
        select(ResearchLogEntry, ResearchDocument)
        .join(ResearchDocument, ResearchDocument.id == ResearchLogEntry.id)
        .where(or_(*locations), ResearchLogEntry.archived_at.is_(None))
    )
    if user_id is not None:
        query = query.where(meeting_read_condition(user_id))
    if not include_meetings:
        query = query.where(
            ~select(Meeting.document_id)
            .where(Meeting.document_id == ResearchLogEntry.id)
            .exists()
        )
    return query


def updated_order():
    return ResearchLogEntry.updated_at.desc(), ResearchLogEntry.id.desc()
