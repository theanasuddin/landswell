"""Assistants that people let into their account, such as Claude and ChatGPT.

Revision ID: 0044
Revises: 0043
Create Date: 2027-01-02
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision: str = "0044"
down_revision: str | None = "0043"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "app"


def _now(name: str) -> sa.Column[object]:
    return sa.Column(name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)


def upgrade() -> None:
    op.create_table(
        "assistant_apps",
        sa.Column("id", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("returns_to", JSONB(), nullable=False),
        _now("read_at"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_assistant_apps")),
        schema=SCHEMA,
    )
    op.create_table(
        "assistants",
        sa.Column(
            "id", UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False
        ),
        sa.Column("user_id", UUID(as_uuid=True), nullable=False),
        sa.Column("app_id", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("place", sa.Text()),
        sa.Column("may_change", sa.Boolean(), nullable=False),
        _now("allowed_at"),
        sa.Column("connected_at", sa.DateTime(timezone=True)),
        sa.Column("used_at", sa.DateTime(timezone=True)),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_assistants")),
        sa.ForeignKeyConstraint(
            ["user_id"],
            [f"{SCHEMA}.profiles.user_id"],
            name=op.f("fk_assistants_user_id_profiles"),
            ondelete="CASCADE",
        ),
        schema=SCHEMA,
    )
    op.create_index(op.f("ix_assistants_user_id"), "assistants", ["user_id"], schema=SCHEMA)
    op.create_table(
        "assistant_keys",
        sa.Column("digest", sa.LargeBinary(), nullable=False),
        sa.Column("assistant_id", UUID(as_uuid=True), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("details", JSONB(none_as_null=True)),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True)),
        sa.PrimaryKeyConstraint("digest", name=op.f("pk_assistant_keys")),
        sa.ForeignKeyConstraint(
            ["assistant_id"],
            [f"{SCHEMA}.assistants.id"],
            name=op.f("fk_assistant_keys_assistant_id_assistants"),
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(
            "kind in ('code', 'access', 'refresh')", name=op.f("ck_assistant_keys_kind_known")
        ),
        schema=SCHEMA,
    )
    op.create_index(
        op.f("ix_assistant_keys_assistant_id"), "assistant_keys", ["assistant_id"], schema=SCHEMA
    )
    # Which of them saved or moved a job.
    op.add_column("application_events", sa.Column("done_by", sa.Text()), schema=SCHEMA)
    for name in ("assistant_apps", "assistants", "assistant_keys"):
        op.execute(f"alter table {SCHEMA}.{name} enable row level security")


def downgrade() -> None:
    op.drop_column("application_events", "done_by", schema=SCHEMA)
    for name in ("assistant_keys", "assistants", "assistant_apps"):
        op.drop_table(name, schema=SCHEMA)
