"""Organization balance snapshots and read-only overview grants."""

import sqlalchemy as sa
from alembic import op

revision = "0106_finance_overview"
down_revision = "0105_organization_finance"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "finance_overview_grants",
        sa.Column(
            "membership_id",
            sa.Integer,
            sa.ForeignKey("lab_users.id", ondelete="CASCADE"),
            primary_key=True,
        ),
    )
    op.create_table(
        "finance_bank_balances",
        sa.Column("org_id", sa.Uuid, sa.ForeignKey("labs.id"), primary_key=True),
        sa.Column("day", sa.Date, primary_key=True),
        sa.Column("amount", sa.BigInteger, nullable=False),
        sa.Column("revision", sa.Integer, nullable=False),
    )


def downgrade():
    used = op.get_bind().scalar(
        sa.text(
            "SELECT EXISTS (SELECT 1 FROM finance_overview_grants) OR "
            "EXISTS (SELECT 1 FROM finance_bank_balances)"
        )
    )
    if used:
        raise RuntimeError(
            "Preserve financial balances and access grants before downgrade"
        )
    op.drop_table("finance_bank_balances")
    op.drop_table("finance_overview_grants")
