"""Optional purchase responsibility independent of membership and access grants."""

import sqlalchemy as sa
from alembic import op

revision = "0118_unit_purchases"
down_revision = "0117_unit_scope"
branch_labels = None
depends_on = None


def upgrade():
    # The bootstrap migrations build some tables from the current ORM.
    schema = sa.inspect(op.get_bind())
    if "responsible_unit_id" not in {c["name"] for c in schema.get_columns("purchase_requests")}:
        op.add_column("purchase_requests", sa.Column("responsible_unit_id", sa.Integer(), nullable=True))
    if "ix_purchase_requests_responsible_unit_id" not in {i["name"] for i in schema.get_indexes("purchase_requests")}:
        op.create_index("ix_purchase_requests_responsible_unit_id", "purchase_requests", ["responsible_unit_id"])
    if not any(fk["constrained_columns"] == ["responsible_unit_id"] for fk in schema.get_foreign_keys("purchase_requests")):
        op.create_foreign_key(
            "fk_purchase_responsible_unit", "purchase_requests", "groups",
            ["responsible_unit_id"], ["id"], ondelete="RESTRICT",
        )


def downgrade():
    # PostgreSQL drops the column's index and foreign key with it.
    op.drop_column("purchase_requests", "responsible_unit_id")
