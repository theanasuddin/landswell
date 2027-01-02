"""Three more systems for job boards, ads that are opened one by one, and very large employers.

Revision ID: 0034
Revises: 0033
Create Date: 2027-01-01
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0034"
down_revision: str | None = "0033"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BEFORE = "ats in ('greenhouse', 'lever', 'ashby', 'recruitee', 'teamtailor')"
NOW = BEFORE.replace(")", ", 'workable', 'smartrecruiters', 'personio')")


def upgrade() -> None:
    op.drop_constraint(op.f("ck_companies_ats_known"), "companies", schema="app", type_="check")
    op.create_check_constraint(op.f("ck_companies_ats_known"), "companies", NOW, schema="app")
    op.add_column(
        "companies",
        sa.Column("tech_only", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        schema="app",
    )
    op.add_column("job_postings", sa.Column("read_at", sa.DateTime(timezone=True)), schema="app")


def downgrade() -> None:
    op.drop_column("job_postings", "read_at", schema="app")
    op.drop_column("companies", "tech_only", schema="app")
    op.drop_constraint(op.f("ck_companies_ats_known"), "companies", schema="app", type_="check")
    op.create_check_constraint(op.f("ck_companies_ats_known"), "companies", BEFORE, schema="app")
