"""Letters can fill a page too, so their length has a name and isn't only short or not.

`short` stays until the next migration, because the server before this one still reads it while
the new one starts.

Revision ID: 0026
Revises: 0025
Create Date: 2027-01-01
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0026"
down_revision: str | None = "0025"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "app"


def upgrade() -> None:
    op.add_column(
        "application_texts",
        sa.Column("length", sa.Text(), server_default=sa.text("'usual'"), nullable=False),
        schema=SCHEMA,
    )
    op.execute(f"update {SCHEMA}.application_texts set length = 'short' where short")
    op.create_check_constraint(
        "ck_application_texts_length",
        "application_texts",
        "length in ('short', 'usual', 'page')",
        schema=SCHEMA,
    )


def downgrade() -> None:
    op.drop_column("application_texts", "length", schema=SCHEMA)
