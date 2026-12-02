"""Project allocation for inventory held in the existing ledger."""

import sqlalchemy as sa
from alembic import op

revision = "0104_project_inventory"
down_revision = "0103_merge_import_receipts"
branch_labels = None
depends_on = None

TABLES = ("resource_lots", "inventory_events", "inventory_reservations")


def upgrade():
    for table in TABLES:
        # Revision 0007 creates these tables from the model registry on a clean install.
        if "project_id" in {
            col["name"] for col in sa.inspect(op.get_bind()).get_columns(table)
        }:
            continue
        op.add_column(table, sa.Column("project_id", sa.UUID(), nullable=True))
        op.create_foreign_key(
            f"fk_{table}_project",
            table,
            "projects",
            ["project_id"],
            ["id"],
            ondelete="RESTRICT",
        )
        op.create_index(f"ix_{table}_project_id", table, ["project_id"])

    # Preserve project attribution on existing research reservations. Anonymous
    # shelf reservations have no project evidence and remain unassigned.
    op.execute("""
        UPDATE inventory_reservations AS i SET project_id = t.project_id
        FROM research_resource_reservations rr
        JOIN research_actions a ON a.id = rr.action_id
        JOIN research_runs r ON r.id = a.run_id
        JOIN research_tasks t ON t.id = r.task_id
        WHERE rr.inventory_reservation_id = i.id AND i.lab_id = t.lab_id
          AND i.project_id IS NULL
    """)


def downgrade():
    # Dropping ownership would silently make dedicated stock shared.
    if any(
        op.get_bind().scalar(
            sa.text(
                f"SELECT EXISTS (SELECT 1 FROM {table} WHERE project_id IS NOT NULL)"
            )
        )
        for table in TABLES
    ):
        raise RuntimeError("Cannot discard existing inventory project assignments")
    for table in reversed(TABLES):
        op.drop_column(table, "project_id")
