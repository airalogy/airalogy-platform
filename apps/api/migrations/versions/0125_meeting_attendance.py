"""Attendance recorded after an invitation must not imply material access."""

import sqlalchemy as sa
from alembic import op

revision = "0125_meeting_attendance"
down_revision = "0124_meeting_assets"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "meeting_participants",
        sa.Column("attendance_only", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade():
    if op.get_bind().scalar(sa.text("SELECT EXISTS (SELECT 1 FROM meeting_participants WHERE attendance_only)")):
        raise RuntimeError("Cannot remove attendance restrictions while walk-in participants exist")
    op.drop_column("meeting_participants", "attendance_only")
