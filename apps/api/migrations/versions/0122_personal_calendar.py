"""Only individual appointments are stored. Meetings and work stay in their source tables."""

import sqlalchemy as sa
from alembic import op

revision = "0122_personal_calendar"
down_revision = "0121_organization_modules"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "personal_events",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("owner_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("all_day", sa.Boolean(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.CheckConstraint("ends_at > starts_at", name="ck_personal_event_interval"),
    )
    op.create_index("ix_personal_events_owner_start", "personal_events", ["owner_id", "starts_at"])


def downgrade():
    if op.get_bind().scalar(sa.text("SELECT EXISTS (SELECT 1 FROM personal_events)")):
        raise RuntimeError("Downgrade would discard personal events. Archive them first.")
    op.drop_table("personal_events")
