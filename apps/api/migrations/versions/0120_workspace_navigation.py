"""Personal shortcuts to workspace sections, separate from pinned resources."""

import sqlalchemy as sa
from alembic import op

revision = "0120_workspace_navigation"
down_revision = "0119_university"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "workspace_navigation_pins",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("entry", sa.String(32), nullable=False),
        sa.UniqueConstraint("user_id", "entry", name="uq_workspace_navigation_user_entry"),
    )


def downgrade():
    op.drop_table("workspace_navigation_pins")
