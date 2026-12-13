"""Explicit weekly focus and private meeting action history."""

from alembic import op
import sqlalchemy as sa

revision = "0114_action_planning"
down_revision = "0113_meeting_rooms"
branch_labels = None
depends_on = None

TABLES = ("project_work", "meeting_follow_ups")


def upgrade():
    for table in TABLES:
        op.add_column(table, sa.Column("plan_week", sa.Date()))
        op.add_column(table, sa.Column("long_term", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.create_table(
        "meeting_follow_up_events",
        sa.Column("task_id", sa.Uuid(), sa.ForeignKey("meeting_follow_ups.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("revision", sa.Integer(), primary_key=True),
        sa.Column("actor_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("request_id", sa.Uuid()),
        sa.Column("digest", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.UniqueConstraint("task_id", "request_id"),
    )


def downgrade():
    db = op.get_bind()
    if db.scalar(sa.text("SELECT 1 FROM meeting_follow_up_events LIMIT 1")) or any(
        db.scalar(sa.text(f"SELECT 1 FROM {table} WHERE plan_week IS NOT NULL OR long_term LIMIT 1"))
        for table in TABLES
    ):
        raise RuntimeError("Cannot discard action plans or meeting feedback")
    op.drop_table("meeting_follow_up_events")
    for table in TABLES:
        op.drop_column(table, "long_term")
        op.drop_column(table, "plan_week")
