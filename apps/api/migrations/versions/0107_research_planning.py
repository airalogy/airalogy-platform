"""Project planning, personal recording drafts and organization purchase requests."""

from alembic import op
import sqlalchemy as sa

revision = "0107_research_planning"
down_revision = "0106_finance_overview"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "project_work",
        sa.Column(
            "next_work_id",
            sa.Uuid,
            sa.ForeignKey("research_tasks.id", ondelete="SET NULL"),
        ),
    )
    op.add_column("project_work", sa.Column("planned_protocol", sa.JSON))
    op.create_table(
        "project_planned_records",
        sa.Column(
            "task_id",
            sa.Uuid,
            sa.ForeignKey("project_work.task_id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("user_id", sa.Uuid, sa.ForeignKey("users.id"), primary_key=True),
        sa.Column("draft_key", sa.String(128), primary_key=True),
        sa.Column("record_id", sa.Uuid, unique=True, nullable=False),
        sa.Column("record_version", sa.Integer, nullable=False),
        sa.ForeignKeyConstraint(
            ["record_id", "record_version"],
            ["records.id", "records.version"],
            ondelete="CASCADE",
        ),
        sa.Column("digest", sa.String(64), nullable=False),
    )
    op.create_table(
        "recording_drafts",
        sa.Column(
            "user_id",
            sa.Uuid,
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "protocol_id",
            sa.Uuid,
            sa.ForeignKey("protocols.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("draft_key", sa.String(128), primary_key=True),
        sa.Column("revision", sa.Integer, nullable=False),
        sa.Column("content", sa.JSON),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "purchase_requests",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column(
            "org_id",
            sa.Uuid,
            sa.ForeignKey("labs.id", ondelete="CASCADE"),
            index=True,
            nullable=False,
        ),
        sa.Column("applicant", sa.Uuid, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("handler", sa.Uuid, sa.ForeignKey("users.id")),
        sa.Column("item", sa.String, nullable=False),
        sa.Column("quantity", sa.String, nullable=False),
        sa.Column("purpose", sa.String, nullable=False),
        sa.Column("needed_on", sa.Date),
        sa.Column("state", sa.String, nullable=False),
        sa.Column("revision", sa.Integer, nullable=False),
        sa.Column("history", sa.JSON, nullable=False),
    )


def downgrade():
    if op.get_bind().scalar(
        sa.text(
            "SELECT EXISTS (SELECT 1 FROM project_work WHERE next_work_id IS NOT NULL OR planned_protocol::text NOT IN ('null')) OR EXISTS (SELECT 1 FROM project_planned_records) OR EXISTS (SELECT 1 FROM recording_drafts) OR EXISTS (SELECT 1 FROM purchase_requests)"
        )
    ):
        raise RuntimeError(
            "Preserve planning, purchasing and draft data before downgrading"
        )
    for table in ("purchase_requests", "recording_drafts", "project_planned_records"):
        op.drop_table(table)
    op.drop_column("project_work", "planned_protocol")
    op.drop_column("project_work", "next_work_id")
