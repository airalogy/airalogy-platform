"""Allow universities without changing existing organizations or roles."""

from alembic import op

revision = "0119_university"
down_revision = "0118_unit_purchases"
branch_labels = None
depends_on = None


def _change_types(values):
    op.drop_constraint("ck_labs_organization_type", "labs", type_="check")
    op.create_check_constraint(
        "ck_labs_organization_type", "labs", f"organization_type IN ({values})"
    )


def upgrade():
    _change_types("'laboratory', 'company', 'institution', 'university', 'other'")


def downgrade():
    # Do not silently relabel organizations during a rollback.
    if op.get_bind().exec_driver_sql(
        "SELECT 1 FROM labs WHERE organization_type = 'university' LIMIT 1"
    ).first():
        raise RuntimeError("Change university organizations to a supported type before downgrade")
    _change_types("'laboratory', 'company', 'institution', 'other'")
