"""Whether someone has taken the tour of their first day, or doesn't want it.

Revision ID: 0040
Revises: 0039
Create Date: 2027-01-02
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0040"
down_revision: str | None = "0039"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("profiles", sa.Column("toured_at", sa.DateTime(timezone=True)), schema="app")


def downgrade() -> None:
    op.drop_column("profiles", "toured_at", schema="app")
