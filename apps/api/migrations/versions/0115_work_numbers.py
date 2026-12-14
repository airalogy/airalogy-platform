"""Stable, project-local numbers for collaborative work only."""

import sqlalchemy as sa
from alembic import op

revision = "0115_work_numbers"
down_revision = "0114_action_planning"
branch_labels = None
depends_on = None


def upgrade():
    # Revision 0009 creates research_tasks from current metadata on fresh installs.
    inspector = sa.inspect(op.get_bind())
    if "work_number" not in {c["name"] for c in inspector.get_columns("research_tasks")}:
        op.add_column("research_tasks", sa.Column("work_number", sa.Integer()))
    op.create_table(
        "project_work_counters",
        sa.Column("project_id", sa.UUID(), sa.ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("last_number", sa.Integer(), nullable=False),
    )
    # Archived items keep their own numbers. UUID breaks creation-time ties.
    op.execute("""
        WITH ranked AS (
            SELECT t.id, row_number() OVER (
                PARTITION BY t.project_id ORDER BY t.created_at, t.id
            ) AS n
            FROM research_tasks t JOIN project_work w ON w.task_id = t.id
        )
        UPDATE research_tasks t SET work_number = ranked.n
        FROM ranked WHERE ranked.id = t.id
    """)
    op.execute("""
        INSERT INTO project_work_counters (project_id, last_number)
        SELECT project_id, max(work_number) FROM research_tasks
        WHERE work_number IS NOT NULL GROUP BY project_id
    """)
    if "uq_task_work_number" not in {c["name"] for c in inspector.get_unique_constraints("research_tasks")}:
        op.create_unique_constraint("uq_task_work_number", "research_tasks", ["project_id", "work_number"])
    if "ck_task_work_number_positive" not in {c["name"] for c in inspector.get_check_constraints("research_tasks")}:
        op.create_check_constraint("ck_task_work_number_positive", "research_tasks", "work_number > 0")


def downgrade():
    if op.get_bind().scalar(sa.text("SELECT EXISTS (SELECT 1 FROM project_work_counters)")):
        raise RuntimeError("Restore the verified backup to avoid losing issued work numbers")
    op.drop_constraint("ck_task_work_number_positive", "research_tasks", type_="check")
    op.drop_constraint("uq_task_work_number", "research_tasks", type_="unique")
    op.drop_table("project_work_counters")
    op.drop_column("research_tasks", "work_number")
