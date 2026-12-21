"""Optional project responsibility independent of membership and access grants."""

import sqlalchemy as sa
from alembic import op

revision = "0117_unit_scope"
down_revision = "0116_protocol_sources"
branch_labels = None
depends_on = None


def upgrade():
    # The bootstrap migrations build some tables from the current ORM.
    schema = sa.inspect(op.get_bind())
    if "type_label" not in {c["name"] for c in schema.get_columns("groups")}:
        op.add_column("groups", sa.Column("type_label", sa.String(32), nullable=True))
    if "responsible_unit_id" not in {c["name"] for c in schema.get_columns("projects")}:
        op.add_column("projects", sa.Column("responsible_unit_id", sa.Integer(), nullable=True))
    if "ix_projects_responsible_unit_id" not in {i["name"] for i in schema.get_indexes("projects")}:
        op.create_index("ix_projects_responsible_unit_id", "projects", ["responsible_unit_id"])
    if not any(fk["constrained_columns"] == ["responsible_unit_id"] for fk in schema.get_foreign_keys("projects")):
        op.create_foreign_key(
            "fk_project_responsible_unit", "projects", "groups",
            ["responsible_unit_id"], ["id"], ondelete="RESTRICT",
        )


def downgrade():
    # PostgreSQL drops the column's index and foreign key with it.
    op.drop_column("projects", "responsible_unit_id")
    op.drop_column("groups", "type_label")
