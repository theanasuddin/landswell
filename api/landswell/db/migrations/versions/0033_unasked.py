"""Open applications: a job that somebody made themselves, because the employer hasn't advertised
any. It says which kind of work it's about, and what jobs of that kind ask for.

Revision ID: 0033
Revises: 0032
Create Date: 2027-01-01
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0033"
down_revision: str | None = "0032"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("jobs", sa.Column("unasked", JSONB(none_as_null=True)), schema="app")


def downgrade() -> None:
    op.drop_column("jobs", "unasked", schema="app")
