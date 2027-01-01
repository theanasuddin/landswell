"""Documents that people make besides a CV and letters: a list of references, a sheet with their
projects, and a text of their own, such as a research plan. Files of these kinds can come from
elsewhere, too.

Revision ID: 0032
Revises: 0031
Create Date: 2027-01-01
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision: str = "0032"
down_revision: str | None = "0031"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "app"
TABLE = "sheets"
KINDS = ("references", "projects", "statement")
WITHOUT = (
    "work_certificate", "diploma", "transcript", "certificate", "language", "reference",
    "work_sample", "other",
)  # fmt: skip
KNOWN = "ck_attachments_kind_known"


def _in_list(values: Sequence[str]) -> str:
    return f"kind in ({', '.join(f"'{value}'" for value in values)})"


def _time(name: str) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)


def upgrade() -> None:
    op.create_table(
        TABLE,
        sa.Column(
            "id", UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False
        ),
        sa.Column("user_id", UUID(as_uuid=True), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("title", sa.Text()),
        sa.Column("content", JSONB(), nullable=False),
        sa.Column("application_id", UUID(as_uuid=True)),
        sa.Column("company", sa.Text()),
        _time("created_at"),
        _time("updated_at"),
        sa.PrimaryKeyConstraint("id", name=f"pk_{TABLE}"),
        sa.ForeignKeyConstraint(
            ["user_id"],
            [f"{SCHEMA}.profiles.user_id"],
            name=f"fk_{TABLE}_user_id_profiles",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["application_id"],
            [f"{SCHEMA}.applications.id"],
            name=f"fk_{TABLE}_application_id_applications",
            ondelete="SET NULL",
        ),
        sa.CheckConstraint(_in_list(KINDS), name=op.f(f"ck_{TABLE}_kind_known")),
        schema=SCHEMA,
    )
    op.create_index(f"ix_{TABLE}_user_id", TABLE, ["user_id"], schema=SCHEMA)
    op.create_index(f"ix_{TABLE}_application_id", TABLE, ["application_id"], schema=SCHEMA)
    op.execute(f"alter table {SCHEMA}.{TABLE} enable row level security")
    op.drop_constraint(op.f(KNOWN), "attachments", schema=SCHEMA)
    op.create_check_constraint(op.f(KNOWN), "attachments", _in_list(WITHOUT + KINDS), schema=SCHEMA)


def downgrade() -> None:
    op.execute(f"update {SCHEMA}.attachments set kind = 'other' where {_in_list(KINDS)}")
    op.drop_constraint(op.f(KNOWN), "attachments", schema=SCHEMA)
    op.create_check_constraint(op.f(KNOWN), "attachments", _in_list(WITHOUT), schema=SCHEMA)
    op.drop_table(TABLE, schema=SCHEMA)
