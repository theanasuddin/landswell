"""A second step at sign-in: the spare code for a lost phone, who has heard about it, emails that
say so, and files that stay shut until both steps are done.

Revision ID: 0039
Revises: 0038
Create Date: 2027-01-02
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0039"
down_revision: str | None = "0038"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "app"
KIND = "ck_emails_kind_known"
BEFORE = ("welcome", "daily", "alert", "closing", "interview", "week", "owner", "message")


def _allow(*kinds: str) -> None:
    op.drop_constraint(op.f(KIND), "emails", schema=SCHEMA, type_="check")
    listed = ", ".join(f"'{kind}'" for kind in kinds)
    op.create_check_constraint(op.f(KIND), "emails", f"kind in ({listed})", schema=SCHEMA)


def upgrade() -> None:
    op.create_table(
        "second_steps",
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("spare_hash", sa.LargeBinary()),
        sa.Column("spare_made_at", sa.DateTime(timezone=True)),
        sa.Column("told_at", sa.DateTime(timezone=True)),
        sa.PrimaryKeyConstraint("user_id", name=op.f("pk_second_steps")),
        sa.ForeignKeyConstraint(
            ["user_id"],
            [f"{SCHEMA}.profiles.user_id"],
            name=op.f("fk_second_steps_user_id_profiles"),
            ondelete="CASCADE",
        ),
        schema=SCHEMA,
    )
    op.execute("alter table app.second_steps enable row level security")
    _allow(*BEFORE, "account")
    # Supabase Storage asks the database who may open a file, and not our API. So it has to know
    # about the second step as well. A browser's token can't read the table of factors itself, and
    # it can only ask this about its own person.
    #
    # There's neither storage nor sign-in in plain Postgres (CI, local). Where they are, this
    # tries the rule out right away as somebody who's signed in. If anything's wrong with it, the
    # migration fails and nothing has changed.
    op.execute(
        """
        do $$
        begin
          if to_regclass('storage.objects') is null or to_regclass('auth.mfa_factors') is null then
            return;
          end if;
          perform 1 from auth.sessions limit 1;
          -- The API looks at these as well. If rows were hidden from it, everybody would seem to be
          -- signed out.
          if row_security_active('auth.sessions') or row_security_active('auth.mfa_factors') then
            raise exception 'The API can''t see the sessions or the phones of Supabase Auth.';
          end if;
          execute $function$
            create or replace function app.has_done_all_steps() returns boolean
            language sql stable security definer set search_path = ''
            as 'select coalesce((select auth.jwt() ->> ''aal''), ''aal1'') = ''aal2''
                or not exists (
                  select 1 from auth.mfa_factors
                  where user_id = (select auth.uid()) and status = ''verified''
                )'
          $function$;
          execute 'revoke all on function app.has_done_all_steps() from public';
          execute 'grant usage on schema app to authenticated';
          execute 'grant execute on function app.has_done_all_steps() to authenticated';
          execute 'drop policy if exists "All steps of signing in are done" on storage.objects';
          execute $policy$
            create policy "All steps of signing in are done" on storage.objects
            as restrictive for all to authenticated
            using ((select app.has_done_all_steps()))
            with check ((select app.has_done_all_steps()))
          $policy$;
          execute 'set local role authenticated';
          perform app.has_done_all_steps();
          perform 1 from storage.objects limit 1;
          execute 'reset role';
        end
        $$;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        do $$
        begin
          if to_regclass('storage.objects') is not null then
            execute 'drop policy if exists "All steps of signing in are done" on storage.objects';
          end if;
          execute 'drop function if exists app.has_done_all_steps()';
        end
        $$;
        """
    )
    op.execute("delete from app.emails where kind = 'account'")
    _allow(*BEFORE)
    op.drop_table("second_steps", schema=SCHEMA)
