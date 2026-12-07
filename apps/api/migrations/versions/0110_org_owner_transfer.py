"""Retain requests and outcomes of single-organization ownership transfers."""

import sqlalchemy as sa
from alembic import op

revision = "0110_org_owner_transfer"
down_revision = "0109_project_navigation"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "organization_owner_transfers",
        sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("uuid_generate_v7()")),
        sa.Column("lab_id", sa.Uuid(), sa.ForeignKey("labs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("previous_owner_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("successor_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("recovery_reference", sa.String(160)),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("closed_at", sa.DateTime()),
        sa.Column("closed_by_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT")),
    )
    op.create_index("uq_org_owner_transfer_pending", "organization_owner_transfers", ["lab_id"],
                    unique=True, postgresql_where=sa.text("status = 'pending'"))


def downgrade():
    op.execute("LOCK TABLE organization_owner_transfers IN ACCESS EXCLUSIVE MODE")
    if op.get_bind().scalar(sa.text("SELECT EXISTS (SELECT FROM organization_owner_transfers)")):
        raise RuntimeError("Retain the ownership transfer history when rolling back")
    op.drop_table("organization_owner_transfers")
