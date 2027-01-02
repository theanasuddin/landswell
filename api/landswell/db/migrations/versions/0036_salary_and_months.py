"""The lowest salary someone wants, and what the ads of each month asked for.

Revision ID: 0036
Revises: 0035
Create Date: 2027-01-02
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0036"
down_revision: str | None = "0035"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("preferences", sa.Column("lowest_salary", sa.Integer()), schema="app")
    op.create_check_constraint(
        op.f("ck_preferences_lowest_salary_range"),
        "preferences",
        "lowest_salary between 100 and 50000",
        schema="app",
    )
    op.create_table(
        "market_months",
        sa.Column("month", sa.Date(), nullable=False),
        sa.Column("counts", JSONB(), nullable=False),
        sa.Column("counted_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("month", name=op.f("pk_market_months")),
        schema="app",
    )
    op.execute("alter table app.market_months enable row level security")


def downgrade() -> None:
    op.drop_table("market_months", schema="app")
    op.drop_column("preferences", "lowest_salary", schema="app")
