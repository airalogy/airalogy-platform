"""Persist the result of a confirmed Record import in the same transaction."""

import sqlalchemy as sa
from alembic import op

revision = "0098_record_import_receipts"
down_revision = "0097_external_project_coverage"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "record_import_receipts",
        sa.Column("token_hash", sa.String(64), primary_key=True),
        sa.Column(
            "protocol_id",
            sa.Uuid(),
            sa.ForeignKey("protocols.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("file_sha256", sa.String(64), nullable=False),
        sa.Column("record_ids", sa.JSON(), nullable=False),
    )
    op.create_index(
        "ix_record_import_receipts_protocol_id",
        "record_import_receipts",
        ["protocol_id"],
    )
    op.create_index(
        "ix_record_import_receipts_user_id", "record_import_receipts", ["user_id"]
    )


def downgrade():
    op.execute("LOCK TABLE record_import_receipts IN ACCESS EXCLUSIVE MODE")
    if op.get_bind().scalar(
        sa.text("SELECT EXISTS (SELECT 1 FROM record_import_receipts)")
    ):
        raise RuntimeError(
            "Preserve confirmed Record import receipts before downgrading"
        )
    op.drop_table("record_import_receipts")
