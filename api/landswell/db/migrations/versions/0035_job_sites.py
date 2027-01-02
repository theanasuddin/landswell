"""Job sites with the ads of many employers.

Revision ID: 0035
Revises: 0034
Create Date: 2027-01-02
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0035"
down_revision: str | None = "0034"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BEFORE = (
    "ats in ('greenhouse', 'lever', 'ashby', 'recruitee', 'teamtailor', 'workable', "
    "'smartrecruiters', 'personio')"
)
NOW = BEFORE.replace(")", ", 'platsbanken', 'himalayas')")


def upgrade() -> None:
    op.drop_constraint(op.f("ck_companies_ats_known"), "companies", schema="app", type_="check")
    op.create_check_constraint(op.f("ck_companies_ats_known"), "companies", NOW, schema="app")
    op.add_column("companies", sa.Column("read_to", sa.DateTime(timezone=True)), schema="app")
    op.add_column("job_postings", sa.Column("ends_at", sa.DateTime(timezone=True)), schema="app")
    op.add_column("job_postings", sa.Column("apply_url", sa.Text()), schema="app")


def downgrade() -> None:
    op.drop_column("job_postings", "apply_url", schema="app")
    op.drop_column("job_postings", "ends_at", schema="app")
    op.drop_column("companies", "read_to", schema="app")
    op.execute("delete from app.companies where ats in ('platsbanken', 'himalayas')")
    op.drop_constraint(op.f("ck_companies_ats_known"), "companies", schema="app", type_="check")
    op.create_check_constraint(op.f("ck_companies_ats_known"), "companies", BEFORE, schema="app")
