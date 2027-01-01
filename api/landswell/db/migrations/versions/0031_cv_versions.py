"""Several versions of a CV: one for backend jobs, one for data jobs.

A version is a list of changes to someone's profile, the same kind that the CV for one job has.
The CV for a job remembers which one it began from.

Revision ID: 0031
Revises: 0030
Create Date: 2027-01-01
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID

revision: str = "0031"
down_revision: str | None = "0030"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "app"
VERSIONS, CVS = "cv_versions", "application_cvs"
BEGAN_FROM = f"fk_{CVS}_version_id_{VERSIONS}"


def _time(name: str) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)


def upgrade() -> None:
    op.create_table(
        VERSIONS,
        sa.Column(
            "id", UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False
        ),
        sa.Column("user_id", UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("roles", ARRAY(sa.Text()), server_default=sa.text("'{}'"), nullable=False),
        sa.Column("changes", JSONB(), server_default=sa.text("'[]'"), nullable=False),
        _time("created_at"),
        _time("updated_at"),
        sa.PrimaryKeyConstraint("id", name=f"pk_{VERSIONS}"),
        sa.ForeignKeyConstraint(
            ["user_id"],
            [f"{SCHEMA}.profiles.user_id"],
            name=f"fk_{VERSIONS}_user_id_profiles",
            ondelete="CASCADE",
        ),
        schema=SCHEMA,
    )
    op.create_index(f"ix_{VERSIONS}_user_id", VERSIONS, ["user_id"], schema=SCHEMA)
    op.execute(f"alter table {SCHEMA}.{VERSIONS} enable row level security")
    op.add_column(CVS, sa.Column("version_id", UUID(as_uuid=True)), schema=SCHEMA)
    op.create_foreign_key(
        BEGAN_FROM,
        CVS,
        VERSIONS,
        ["version_id"],
        ["id"],
        source_schema=SCHEMA,
        referent_schema=SCHEMA,
        ondelete="SET NULL",
    )
    op.create_index(f"ix_{CVS}_version_id", CVS, ["version_id"], schema=SCHEMA)


def downgrade() -> None:
    op.drop_index(f"ix_{CVS}_version_id", CVS, schema=SCHEMA)
    op.drop_constraint(BEGAN_FROM, CVS, schema=SCHEMA, type_="foreignkey")
    op.drop_column(CVS, "version_id", schema=SCHEMA)
    op.drop_table(VERSIONS, schema=SCHEMA)
