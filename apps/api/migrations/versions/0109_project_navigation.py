"""Persist project navigation defaults and per-account overrides."""

import sqlalchemy as sa
from alembic import op

revision = "0109_project_navigation"
down_revision = "0108_protocol_version_author"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "project_navigation_defaults",
        sa.Column("project_id", sa.Uuid(), sa.ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("pinned", sa.JSON(), nullable=False),
    )
    op.create_table(
        "project_navigation_preferences",
        sa.Column("project_id", sa.Uuid(), sa.ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("pinned", sa.JSON(), nullable=False),
    )


def downgrade():
    op.execute("LOCK TABLE project_navigation_defaults, project_navigation_preferences IN ACCESS EXCLUSIVE MODE")
    if op.get_bind().scalar(sa.text(
        "SELECT EXISTS (SELECT FROM project_navigation_defaults) OR EXISTS (SELECT FROM project_navigation_preferences)"
    )):
        raise RuntimeError("Saved project navigation settings exist; retain this schema on application rollback")
    op.drop_table("project_navigation_preferences")
    op.drop_table("project_navigation_defaults")
