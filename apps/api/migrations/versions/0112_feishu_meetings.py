"""User-delegated Feishu calendar connections and booking receipts."""

import sqlalchemy as sa
from alembic import op

revision = "0112_feishu_meetings"
down_revision = "0111_meeting_booking"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "feishu_meeting_connections",
        sa.Column("lab_id", sa.Uuid(), sa.ForeignKey("labs.id"), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id"), primary_key=True),
        sa.Column("state_hash", sa.String(64)),
        sa.Column("state_until", sa.DateTime(timezone=True)),
        sa.Column("token_ciphertext", sa.Text()),
        sa.Column("subject", sa.String(255)),
        sa.Column("account_name", sa.String(255)),
        sa.Column("tenant", sa.String(255)),
    )
    op.create_table(
        "feishu_meeting_events",
        sa.Column("meeting_id", sa.Uuid(), primary_key=True),
        sa.Column("subject", sa.String(255), nullable=False),
        sa.Column("creation", sa.JSON(none_as_null=True)),
        sa.Column("calendar", sa.String(512), nullable=False),
        sa.Column("event", sa.String(512)),
        sa.Column("fingerprint", sa.String(64)),
        sa.Column("join_url", sa.Text()),
        sa.Column("state", sa.String(32), nullable=False),
        sa.Column("checked_at", sa.DateTime(timezone=True)),
    )


def downgrade():
    for table in ("feishu_meeting_events", "feishu_meeting_connections"):
        op.execute(f"LOCK TABLE {table} IN ACCESS EXCLUSIVE MODE")
        if op.get_bind().scalar(sa.text(f"SELECT EXISTS (SELECT FROM {table})")):
            raise RuntimeError(
                "Retain Feishu connection and booking receipts before downgrade"
            )
    op.drop_table("feishu_meeting_events")
    op.drop_table("feishu_meeting_connections")
