"""Owner-only Aira working drafts, separate from shared resources and chat turns."""

import sqlalchemy as sa
from alembic import op

revision = "0127_aira_drafts"
down_revision = "0126_document_edit_drafts"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "aira_drafts",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column("user_id", sa.UUID(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("project_id", sa.UUID(), sa.ForeignKey("projects.id", ondelete="CASCADE")),
        sa.Column("conversation_id", sa.UUID()),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("versions", sa.JSON(), nullable=False),
        sa.Column("guards", sa.JSON(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    for column in ("user_id", "conversation_id", "updated_at"):
        op.create_index(f"ix_aira_drafts_{column}", "aira_drafts", [column])


def downgrade():
    if op.get_bind().scalar(sa.text("SELECT EXISTS (SELECT 1 FROM aira_drafts)")):
        raise RuntimeError("Preserve private Aira drafts before downgrading")
    op.drop_table("aira_drafts")
