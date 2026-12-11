"""Optional booking details; historical records keep their previous semantics."""
import sqlalchemy as sa
from alembic import op

revision = "0111_meeting_booking"
down_revision = "0110_org_owner_transfer"
branch_labels = None
depends_on = None


def upgrade():
    for table in ("meetings", "meeting_spaces"):
        op.add_column(table, sa.Column("booking", sa.JSON(none_as_null=True)))
    op.add_column("meeting_spaces", sa.Column("booking_status", sa.String(16)))


def downgrade():
    bind = op.get_bind()
    for table in ("meetings", "meeting_spaces"):
        op.execute(f"LOCK TABLE {table} IN ACCESS EXCLUSIVE MODE")
        if bind.scalar(sa.text(f"SELECT EXISTS (SELECT FROM {table} WHERE booking IS NOT NULL)")):
            raise RuntimeError("Preserve existing meeting bookings before downgrade")
    op.drop_column("meeting_spaces", "booking_status")
    for table in ("meeting_spaces", "meetings"):
        op.drop_column(table, "booking")
