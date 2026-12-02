"""Opt-in organization funding, reimbursements and bank reconciliation."""

import sqlalchemy as sa
from alembic import op

revision = "0105_organization_finance"
down_revision = "0104_project_inventory"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "finance_claims",
        sa.Column("number", sa.Integer(), nullable=False),
        sa.UniqueConstraint("org_id", "number"),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("applicant", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("supplier", sa.String(), nullable=True),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("voucher", sa.String(), nullable=True),
        sa.Column("booked_on", sa.Date(), nullable=True),
        sa.ForeignKeyConstraint(
            ["applicant"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["labs.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_finance_claims_applicant"),
        "finance_claims",
        ["applicant"],
        unique=False,
    )
    op.create_index(
        op.f("ix_finance_claims_org_id"), "finance_claims", ["org_id"], unique=False
    )
    op.create_table(
        "finance_events",
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column("actor", sa.Uuid(), nullable=False),
        sa.Column(
            "at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("subject", sa.Uuid(), nullable=False),
        sa.Column("action", sa.String(), nullable=False),
        sa.Column("reason", sa.String(), nullable=False),
        sa.Column("digest", sa.String(), nullable=False),
        sa.ForeignKeyConstraint(
            ["actor"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["labs.id"],
        ),
        sa.PrimaryKeyConstraint("org_id", "request_id"),
    )
    op.create_index(
        op.f("ix_finance_events_subject"), "finance_events", ["subject"], unique=False
    )
    op.create_table(
        "finance_funds",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("budget", sa.BigInteger(), nullable=False),
        sa.Column("manager_id", sa.Uuid(), nullable=True),
        sa.Column("deadline", sa.Date(), nullable=True),
        sa.ForeignKeyConstraint(
            ["manager_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["labs.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_finance_funds_org_id"), "finance_funds", ["org_id"], unique=False
    )
    op.create_table(
        "finance_payments",
        sa.Column("number", sa.Integer(), nullable=False),
        sa.UniqueConstraint("org_id", "number"),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("day", sa.Date(), nullable=True),
        sa.Column("reference", sa.String(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["labs.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("org_id", "reference"),
    )
    op.create_index(
        op.f("ix_finance_payments_org_id"), "finance_payments", ["org_id"], unique=False
    )
    op.create_table(
        "finance_settings",
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("roles", sa.JSON(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["labs.id"],
        ),
        sa.PrimaryKeyConstraint("org_id"),
    )
    op.create_table(
        "finance_expense_lines",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("claim_id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=True),
        sa.Column("fund_id", sa.Uuid(), nullable=True),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("category", sa.String(), nullable=False),
        sa.Column("requested", sa.BigInteger(), nullable=False),
        sa.Column("approved", sa.BigInteger(), nullable=True),
        sa.Column("invoice", sa.String(), nullable=False),
        sa.ForeignKeyConstraint(
            ["claim_id"],
            ["finance_claims.id"],
        ),
        sa.ForeignKeyConstraint(
            ["fund_id"],
            ["finance_funds.id"],
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_finance_expense_lines_claim_id"),
        "finance_expense_lines",
        ["claim_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_finance_expense_lines_fund_id"),
        "finance_expense_lines",
        ["fund_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_finance_expense_lines_project_id"),
        "finance_expense_lines",
        ["project_id"],
        unique=False,
    )
    op.create_table(
        "finance_files",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("claim_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("checksum", sa.String(), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        sa.ForeignKeyConstraint(
            ["claim_id"],
            ["finance_claims.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_finance_files_checksum"), "finance_files", ["checksum"], unique=False
    )
    op.create_index(
        op.f("ix_finance_files_claim_id"), "finance_files", ["claim_id"], unique=False
    )
    op.create_table(
        "finance_receipts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("fund_id", sa.Uuid(), nullable=False),
        sa.Column("amount", sa.BigInteger(), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("reference", sa.String(), nullable=False),
        sa.ForeignKeyConstraint(
            ["fund_id"],
            ["finance_funds.id"],
        ),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["labs.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("org_id", "reference"),
    )
    op.create_index(
        op.f("ix_finance_receipts_fund_id"),
        "finance_receipts",
        ["fund_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_finance_receipts_org_id"), "finance_receipts", ["org_id"], unique=False
    )
    op.create_table(
        "finance_allocations",
        sa.Column("payment_id", sa.Uuid(), nullable=False),
        sa.Column("line_id", sa.Uuid(), nullable=False),
        sa.Column("amount", sa.BigInteger(), nullable=False),
        sa.ForeignKeyConstraint(
            ["line_id"],
            ["finance_expense_lines.id"],
        ),
        sa.ForeignKeyConstraint(
            ["payment_id"],
            ["finance_payments.id"],
        ),
        sa.PrimaryKeyConstraint("payment_id", "line_id"),
    )
    op.create_index(
        op.f("ix_finance_allocations_line_id"),
        "finance_allocations",
        ["line_id"],
        unique=False,
    )


def downgrade():
    if op.get_bind().scalar(sa.text("SELECT EXISTS (SELECT 1 FROM finance_events)")):
        raise RuntimeError("Finance records require a recovery plan")
    op.drop_table("finance_allocations")
    op.drop_table("finance_receipts")
    op.drop_table("finance_files")
    op.drop_table("finance_expense_lines")
    op.drop_table("finance_settings")
    op.drop_table("finance_payments")
    op.drop_table("finance_funds")
    op.drop_table("finance_events")
    op.drop_table("finance_claims")
