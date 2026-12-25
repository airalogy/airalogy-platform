"""Revisioned agendas, meeting chains, discussion privacy and project shortcuts."""

import sqlalchemy as sa
from alembic import op

revision = "0123_meeting_continuity"
down_revision = "0122_personal_calendar"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "meetings",
        sa.Column("previous_id", sa.Uuid(), sa.ForeignKey("meetings.document_id")),
    )
    op.create_index("ix_meetings_previous_id", "meetings", ["previous_id"])
    op.create_table(
        "meeting_agendas",
        sa.Column(
            "meeting_id",
            sa.Uuid(),
            sa.ForeignKey("meetings.document_id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("revision", sa.Integer(), primary_key=True),
        sa.Column("content", sa.JSON(), nullable=False),
    )
    op.add_column(
        "meeting_comments",
        sa.Column("kind", sa.String(16), nullable=False, server_default="comment"),
    )
    op.create_check_constraint(
        "ck_meeting_comment_kind",
        "meeting_comments",
        "kind IN ('comment','review','private')",
    )
    op.add_column(
        "meeting_comments",
        sa.Column("reply_to", sa.Uuid(), sa.ForeignKey("meeting_comments.id")),
    )
    op.add_column(
        "research_documents",
        sa.Column(
            "overview_pin", sa.Boolean(), nullable=False, server_default=sa.false()
        ),
    )


def downgrade():
    if op.get_bind().scalar(
        sa.text("""
        SELECT EXISTS (SELECT 1 FROM meeting_agendas)
            OR EXISTS (SELECT 1 FROM meetings WHERE previous_id IS NOT NULL)
            OR EXISTS (SELECT 1 FROM meeting_comments WHERE kind <> 'comment' OR reply_to IS NOT NULL)
            OR EXISTS (SELECT 1 FROM research_documents WHERE overview_pin)
    """)
    ):
        raise RuntimeError(
            "Downgrade would discard meeting plans, discussion or pinned documents."
        )
    op.drop_column("research_documents", "overview_pin")
    op.drop_column("meeting_comments", "reply_to")
    op.drop_constraint("ck_meeting_comment_kind", "meeting_comments")
    op.drop_column("meeting_comments", "kind")
    op.drop_table("meeting_agendas")
    op.drop_index("ix_meetings_previous_id", table_name="meetings")
    op.drop_column("meetings", "previous_id")
