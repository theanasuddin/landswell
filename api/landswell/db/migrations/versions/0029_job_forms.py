"""What the forms behind ads ask.

One row for each job whose form somebody has looked at. It's the same for everyone, so it's read
once and kept for a while.

Revision ID: 0029
Revises: 0028
Create Date: 2027-01-01
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0029"
down_revision: str | None = "0028"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "app"
FORMS = "job_forms"


def upgrade() -> None:
    op.create_table(
        FORMS,
        sa.Column("job_id", sa.BigInteger(), nullable=False),
        sa.Column("form", JSONB(none_as_null=True)),
        sa.Column("problem", sa.Text()),
        sa.Column(
            "read_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("job_id", name=f"pk_{FORMS}"),
        sa.ForeignKeyConstraint(
            ["job_id"], [f"{SCHEMA}.jobs.id"], name=f"fk_{FORMS}_job_id_jobs", ondelete="CASCADE"
        ),
        schema=SCHEMA,
    )
    op.execute(f"alter table {SCHEMA}.{FORMS} enable row level security")


def downgrade() -> None:
    op.drop_table(FORMS, schema=SCHEMA)
