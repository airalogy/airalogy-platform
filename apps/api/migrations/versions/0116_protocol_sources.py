"""Replace per-version archives with required project-local file manifests."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0116_protocol_sources"
down_revision = "0115_work_numbers"
branch_labels = None
depends_on = None


def _convert(*, restoring=False):
    from app.cli.protocol_archives import archive_key, check_archive, migrate_archive

    conn = op.get_bind()
    # The migration transaction is the cutover boundary. Don't race a publish,
    # soft delete, fork, or garbage collection. A failure leaves old ZIPs intact.
    conn.execute(sa.text("LOCK TABLE protocol_versions IN ACCESS EXCLUSIVE MODE"))
    where = "" if restoring else "WHERE source_manifest IS NULL"
    ids = conn.scalars(
        sa.text(f"SELECT id FROM protocol_versions {where} ORDER BY id")
    ).all()
    for identity in ids:
        row = conn.execute(
            sa.text("""
                SELECT v.protocol_id, p.project_id, v.version, v.meta_data->>'id' AS uid,
                       v.source_manifest
                FROM protocol_versions v JOIN protocols p ON p.id = v.protocol_id
                WHERE v.id = :id
            """),
            {"id": identity},
        ).one()
        try:
            key = archive_key(row.protocol_id, row.version, row.uid)
            if restoring:
                if row.source_manifest["project"] != str(row.project_id):
                    raise ValueError("Unexpected Protocol project")
                conn.connection.run_async(
                    lambda _, k=key, m=row.source_manifest: check_archive(k, m)
                )
            else:
                manifest = conn.connection.run_async(
                    lambda _, project=row.project_id, k=key: migrate_archive(project, k)
                )
                conn.execute(
                    sa.text(
                        "UPDATE protocol_versions SET source_manifest=:manifest WHERE id=:id"
                    ).bindparams(sa.bindparam("manifest", type_=JSONB())),
                    {"manifest": manifest, "id": identity},
                )
        except Exception as error:
            action = (
                "Materialize and verify Protocol ZIPs before downgrading"
                if restoring
                else "Restore the original Protocol ZIP and retry the upgrade"
            )
            raise RuntimeError(
                f"{action}. Protocol version {identity} ({type(error).__name__})"
            ) from error


def upgrade():
    columns = {
        c["name"]: c for c in sa.inspect(op.get_bind()).get_columns("protocol_versions")
    }
    if "source_manifest" not in columns:
        op.add_column("protocol_versions", sa.Column("source_manifest", JSONB()))
    _convert()
    op.alter_column("protocol_versions", "source_manifest", nullable=False)


def downgrade():
    _convert(restoring=True)
    op.drop_column("protocol_versions", "source_manifest")
