"""Meeting-only access to shared file blobs."""

import sqlalchemy as sa
from alembic import op

revision = "0124_meeting_assets"
down_revision = "0123_meeting_continuity"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "meeting_assets",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "meeting_id",
            sa.Uuid(),
            sa.ForeignKey("meetings.document_id"),
            nullable=False,
        ),
        sa.Column("author_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column(
            "blob_id",
            sa.Uuid(),
            sa.ForeignKey("research_file_blobs.id"),
            nullable=False,
        ),
        sa.Column("filename", sa.String(512), nullable=False),
        sa.Column("kind", sa.String(12), nullable=False),
        sa.Column("audience", sa.String(12), nullable=False),
        sa.Column("recipients", sa.JSON(), nullable=False),
        sa.Column("linked", sa.Boolean(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "audience IN ('invited','meeting','selected')",
            name="ck_meeting_asset_audience",
        ),
        sa.CheckConstraint("kind IN ('file','document')", name="ck_meeting_asset_kind"),
    )
    for column in ("meeting_id", "author_id"):
        op.create_index(f"ix_meeting_assets_{column}", "meeting_assets", [column])


def downgrade():
    if op.get_bind().scalar(sa.text("SELECT EXISTS (SELECT 1 FROM meeting_assets)")):
        raise RuntimeError("Preserve meeting materials before downgrading")
    op.drop_table("meeting_assets")
