"""The job sites of the Finnish public sector.

Revision ID: 0037
Revises: 0036
Create Date: 2027-01-02
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0037"
down_revision: str | None = "0036"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BEFORE = (
    "ats in ('greenhouse', 'lever', 'ashby', 'recruitee', 'teamtailor', 'workable', "
    "'smartrecruiters', 'personio', 'platsbanken', 'himalayas')"
)
NOW = BEFORE.replace(")", ", 'valtiolle', 'kuntarekry')")


def upgrade() -> None:
    op.drop_constraint(op.f("ck_companies_ats_known"), "companies", schema="app", type_="check")
    op.create_check_constraint(op.f("ck_companies_ats_known"), "companies", NOW, schema="app")


def downgrade() -> None:
    op.execute("delete from app.companies where ats in ('valtiolle', 'kuntarekry')")
    op.drop_constraint(op.f("ck_companies_ats_known"), "companies", schema="app", type_="check")
    op.create_check_constraint(op.f("ck_companies_ats_known"), "companies", BEFORE, schema="app")
