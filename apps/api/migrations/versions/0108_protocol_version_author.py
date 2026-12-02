"""Track the publisher of new Protocol versions. Historical publishers are unknown."""

import sqlalchemy as sa
from alembic import op

revision = "0108_protocol_version_author"
down_revision = "0107_research_planning"
branch_labels = None
depends_on = None


def upgrade():
    inspector = sa.inspect(op.get_bind())
    if "created_by_user_id" not in {
        c["name"] for c in inspector.get_columns("protocol_versions")
    }:
        op.add_column(
            "protocol_versions",
            sa.Column(
                "created_by_user_id",
                sa.Uuid(),
                sa.ForeignKey("users.id", ondelete="SET NULL"),
            ),
        )
    op.create_index(
        "ix_protocol_versions_created_by_user_id",
        "protocol_versions",
        ["created_by_user_id"],
        if_not_exists=True,
    )


def downgrade():
    op.execute("LOCK TABLE protocol_versions IN ACCESS EXCLUSIVE MODE")
    if op.get_bind().scalar(
        sa.text(
            "SELECT EXISTS (SELECT 1 FROM protocol_versions WHERE created_by_user_id IS NOT NULL)"
        )
    ):
        raise RuntimeError(
            "Protocol publishers are recorded; retain this schema on application rollback"
        )
    op.drop_index(
        "ix_protocol_versions_created_by_user_id", table_name="protocol_versions"
    )
    op.drop_column("protocol_versions", "created_by_user_id")
