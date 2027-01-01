"""What people put on the page around a letter: a subject line, an address, a paragraph of their
own and a list of what goes along.

Revision ID: 0030
Revises: 0029
Create Date: 2027-01-01
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0030"
down_revision: str | None = "0029"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "app"


def upgrade() -> None:
    op.add_column("application_texts", sa.Column("around", JSONB(none_as_null=True)), schema=SCHEMA)


def downgrade() -> None:
    op.drop_column("application_texts", "around", schema=SCHEMA)
