"""Private working copies for shared documents."""

import sqlalchemy as sa
from alembic import op

revision = "0126_document_edit_drafts"
down_revision = "0125_meeting_attendance"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "research_document_edit_drafts",
        sa.Column("document_id", sa.UUID(), sa.ForeignKey("research_documents.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("user_id", sa.UUID(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("base_revision", sa.Integer(), nullable=False),
        sa.Column("token", sa.UUID(), nullable=False),
        sa.Column("content", sa.JSON(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_research_document_edit_drafts_updated_at", "research_document_edit_drafts", ["updated_at"]
    )


def downgrade():
    if op.get_bind().scalar(sa.text("SELECT EXISTS (SELECT 1 FROM research_document_edit_drafts)")):
        raise RuntimeError("Preserve private document drafts before downgrading")
    op.drop_table("research_document_edit_drafts")
