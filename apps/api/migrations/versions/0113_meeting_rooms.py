"""Organization meeting rooms and shared exclusive time slots."""

import sqlalchemy as sa
from alembic import op

revision = "0113_meeting_rooms"
down_revision = "0112_feishu_meetings"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "meeting_room_directory",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "lab_id",
            sa.Uuid(),
            sa.ForeignKey("labs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("address", sa.String(180), nullable=False),
        sa.Column("capacity", sa.Integer()),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.UniqueConstraint("lab_id", "name"),
    )
    op.create_table(
        "meeting_room_reservations",
        sa.Column("meeting_id", sa.Uuid(), primary_key=True),
        sa.Column(
            "project_meeting_id",
            sa.Uuid(),
            sa.ForeignKey("meetings.document_id", ondelete="CASCADE"),
        ),
        sa.Column(
            "space_id",
            sa.Uuid(),
            sa.ForeignKey("meeting_spaces.id", ondelete="CASCADE"),
        ),
        sa.Column(
            "room_id",
            sa.Uuid(),
            sa.ForeignKey("meeting_room_directory.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "owner_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("ends_at > starts_at"),
        sa.CheckConstraint(
            "(project_meeting_id IS NOT NULL AND project_meeting_id = meeting_id AND space_id IS NULL) OR (space_id IS NOT NULL AND space_id = meeting_id AND project_meeting_id IS NULL)"
        ),
    )
    # Same half-open interval constraint as equipment bookings in 0007.
    op.execute("""ALTER TABLE meeting_room_reservations ADD CONSTRAINT ex_meeting_room_no_overlap
        EXCLUDE USING gist (room_id WITH =, tstzrange(starts_at, ends_at, '[)') WITH &&)""")


def downgrade():
    op.execute(
        "LOCK TABLE meeting_room_directory, meeting_room_reservations IN ACCESS EXCLUSIVE MODE"
    )
    if op.get_bind().scalar(
        sa.text("SELECT EXISTS (SELECT FROM meeting_room_directory)")
    ):
        raise RuntimeError(
            "Preserve the meeting room directory and reservations before downgrade"
        )
    op.drop_table("meeting_room_reservations")
    op.drop_table("meeting_room_directory")
