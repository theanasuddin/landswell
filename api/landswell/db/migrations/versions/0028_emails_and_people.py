"""Emails to employers, and the people they go to.

An email is a text of an application like a letter is, with a purpose, a subject and somebody it
goes to. The people that someone writes down are kept by employer, because the next application
there may go to the same ones.

Revision ID: 0028
Revises: 0027
Create Date: 2027-01-01
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision: str = "0028"
down_revision: str | None = "0027"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "app"
TEXTS, EVENTS, PEOPLE = "application_texts", "application_events", "employer_people"


def _allow(table: str, *kinds: str) -> None:
    name = op.f(f"ck_{table}_kind_known")
    op.drop_constraint(name, table, schema=SCHEMA, type_="check")
    listed = ", ".join(f"'{kind}'" for kind in kinds)
    op.create_check_constraint(name, table, f"kind in ({listed})", schema=SCHEMA)


def _time(name: str) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)


def upgrade() -> None:
    op.add_column(TEXTS, sa.Column("purpose", sa.Text()), schema=SCHEMA)
    op.add_column(TEXTS, sa.Column("subject", sa.Text()), schema=SCHEMA)
    op.add_column(TEXTS, sa.Column("recipient", JSONB(none_as_null=True)), schema=SCHEMA)
    op.add_column(TEXTS, sa.Column("sent_at", sa.DateTime(timezone=True)), schema=SCHEMA)
    _allow(TEXTS, "letter", "answer", "email")
    _allow(EVENTS, "stage", "note", "letter", "answer", "cv", "email")
    op.create_check_constraint(
        op.f(f"ck_{TEXTS}_emails_have_a_purpose"),
        TEXTS,
        "(kind = 'email') = (purpose is not null)",
        schema=SCHEMA,
    )
    op.create_table(
        PEOPLE,
        sa.Column(
            "id", UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False
        ),
        sa.Column("user_id", UUID(as_uuid=True), nullable=False),
        sa.Column("employer_key", sa.Text(), nullable=False),
        sa.Column("name", sa.Text()),
        sa.Column("role", sa.Text()),
        sa.Column("email", sa.Text()),
        sa.Column("phone", sa.Text()),
        sa.Column("note", sa.Text()),
        _time("created_at"),
        _time("updated_at"),
        sa.PrimaryKeyConstraint("id", name=f"pk_{PEOPLE}"),
        sa.ForeignKeyConstraint(
            ["user_id"],
            [f"{SCHEMA}.profiles.user_id"],
            name=f"fk_{PEOPLE}_user_id_profiles",
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(
            "name is not null or email is not null", name=op.f(f"ck_{PEOPLE}_somebody")
        ),
        schema=SCHEMA,
    )
    op.create_index(f"ix_{PEOPLE}_user_id", PEOPLE, ["user_id", "employer_key"], schema=SCHEMA)
    op.execute(f"alter table {SCHEMA}.{PEOPLE} enable row level security")


def downgrade() -> None:
    op.drop_table(PEOPLE, schema=SCHEMA)
    for table in (TEXTS, EVENTS):
        op.execute(f"delete from {SCHEMA}.{table} where kind = 'email'")
    op.drop_constraint(
        op.f(f"ck_{TEXTS}_emails_have_a_purpose"), TEXTS, schema=SCHEMA, type_="check"
    )
    _allow(TEXTS, "letter", "answer")
    _allow(EVENTS, "stage", "note", "letter", "answer", "cv")
    for column in ("sent_at", "recipient", "subject", "purpose"):
        op.drop_column(TEXTS, column, schema=SCHEMA)
