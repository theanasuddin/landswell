"""Employers: where we read about them, and what people know about them themselves.

Revision ID: 0027
Revises: 0026
Create Date: 2027-01-01
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision: str = "0027"
down_revision: str | None = "0026"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "app"
TABLES = ("employers", "employer_sources", "employer_notes", "struck_notes")


def _id() -> sa.Column:
    return sa.Column(
        "id", UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False
    )


def _time(name: str, *, nullable: bool = False) -> sa.Column:
    return sa.Column(
        name,
        sa.DateTime(timezone=True),
        server_default=None if nullable else sa.func.now(),
        nullable=nullable,
    )


def _belongs_to(table: str, column: str, parent: str, its: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        [column],
        [f"{SCHEMA}.{parent}.{its}"],
        name=f"fk_{table}_{column}_{parent}",
        ondelete="CASCADE",
    )


def upgrade() -> None:
    op.create_table(
        "employers",
        sa.Column("key", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("website", sa.Text()),
        sa.Column("registered", JSONB(none_as_null=True)),
        sa.Column("steps", JSONB(), server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("problem", sa.Text()),
        _time("reading_since", nullable=True),
        _time("read_at", nullable=True),
        _time("created_at"),
        _time("updated_at"),
        sa.PrimaryKeyConstraint("key", name="pk_employers"),
        schema=SCHEMA,
    )
    op.create_table(
        "employer_sources",
        _id(),
        sa.Column("employer_key", sa.Text(), nullable=False),
        sa.Column("user_id", UUID(as_uuid=True)),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("url", sa.Text()),
        sa.Column("title", sa.Text()),
        sa.Column("plain_text", sa.Text()),
        sa.Column("published_on", sa.Date()),
        _time("read_at"),
        sa.PrimaryKeyConstraint("id", name="pk_employer_sources"),
        _belongs_to("employer_sources", "employer_key", "employers", "key"),
        _belongs_to("employer_sources", "user_id", "profiles", "user_id"),
        sa.CheckConstraint(
            "kind in ('site', 'register', 'wikipedia', 'search', 'link', 'file', 'own')",
            name=op.f("ck_employer_sources_kind_known"),
        ),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_employer_sources_employer_key",
        "employer_sources",
        ["employer_key", "user_id"],
        schema=SCHEMA,
    )
    op.create_table(
        "employer_notes",
        _id(),
        sa.Column("source_id", UUID(as_uuid=True), nullable=False),
        sa.Column("about", sa.Text(), nullable=False),
        sa.Column("says", sa.Text(), nullable=False),
        sa.Column("quote", sa.Text()),
        sa.Column("position", sa.SmallInteger(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_employer_notes"),
        _belongs_to("employer_notes", "source_id", "employer_sources", "id"),
        sa.CheckConstraint(
            "about in ('does', 'customers', 'team', 'tech', 'ways', 'news', 'numbers', 'other')",
            name=op.f("ck_employer_notes_about_known"),
        ),
        schema=SCHEMA,
    )
    op.create_index("ix_employer_notes_source_id", "employer_notes", ["source_id"], schema=SCHEMA)
    op.create_table(
        "struck_notes",
        sa.Column("user_id", UUID(as_uuid=True), nullable=False),
        sa.Column("employer_key", sa.Text(), nullable=False),
        sa.Column("said", sa.Text(), nullable=False),
        _time("created_at"),
        sa.PrimaryKeyConstraint("user_id", "employer_key", "said", name="pk_struck_notes"),
        _belongs_to("struck_notes", "user_id", "profiles", "user_id"),
        _belongs_to("struck_notes", "employer_key", "employers", "key"),
        schema=SCHEMA,
    )
    for table in TABLES:
        op.execute(f"alter table {SCHEMA}.{table} enable row level security")


def downgrade() -> None:
    for table in reversed(TABLES):
        op.drop_table(table, schema=SCHEMA)
