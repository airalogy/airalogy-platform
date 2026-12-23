"""Explicit organization switches, with existing deployments enabled by default."""

import sqlalchemy as sa
from alembic import op

revision = "0121_organization_modules"
down_revision = "0120_workspace_navigation"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "organization_module_changes",
        sa.Column("lab_id", sa.Uuid(), sa.ForeignKey("labs.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("revision", sa.Integer(), primary_key=True),
        sa.Column("module", sa.String(48), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("changed_by", sa.Uuid(), nullable=False),
        sa.Column("changed_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )


def downgrade():
    if op.get_bind().scalar(sa.text("SELECT EXISTS (SELECT 1 FROM organization_module_changes)")):
        raise RuntimeError("Archive module settings before downgrading. Downgrade would discard the organization policy.")
    op.drop_table("organization_module_changes")
