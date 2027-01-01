"""The documents that people make here besides a CV and letters."""

import uuid
from collections.abc import Collection
from contextlib import suppress

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.cv.changes import key_of
from landswell.db.models import Application, Job, Profile, ProfileItem, Sheet
from landswell.profile.store import read_parts
from landswell.sheets.paper import tools_in
from landswell.sheets.shapes import (
    ChosenProject,
    Projects,
    References,
    SheetKind,
    Statement,
    TextPart,
    content_from,
    is_empty,
)

MOST_SHEETS = 30
# What a new sheet of projects has on it. Three that fit say more than all of them.
_TO_BEGIN_WITH = 3


class NoSuchSheet(Exception):
    """There's none with this ID, or it's someone else's."""


class TooManySheets(Exception):
    """There's room for MOST_SHEETS."""


class WrongKind(Exception):
    """A list of references doesn't become a research plan."""


async def find(
    session: AsyncSession, user_id: uuid.UUID, sheet_id: uuid.UUID, *, to_change: bool = False
) -> Sheet:
    query = select(Sheet).where(Sheet.id == sheet_id, Sheet.user_id == user_id)
    if to_change:
        query = query.with_for_update().execution_options(populate_existing=True)
    if (sheet := await session.scalar(query)) is None:
        raise NoSuchSheet
    return sheet


async def all_of(session: AsyncSession, user_id: uuid.UUID) -> list[Sheet]:
    """What they worked on last comes first."""
    rows = await session.scalars(
        select(Sheet)
        .where(Sheet.user_id == user_id)
        .order_by(Sheet.updated_at.desc(), Sheet.created_at.desc())
    )
    return list(rows)


async def for_job(
    session: AsyncSession, user_id: uuid.UUID, application_id: uuid.UUID
) -> list[Sheet]:
    """Those that can go along with this application: the ones made for it first, and none that
    was made for another one."""
    found = [
        sheet
        for sheet in await all_of(session, user_id)
        if sheet.application_id == application_id
        or (sheet.application_id is None and sheet.company is None)
    ]
    found.sort(key=lambda sheet: sheet.application_id is None)
    return found


async def create(
    session: AsyncSession,
    user_id: uuid.UUID,
    kind: SheetKind,
    title: str | None,
    content: References | Projects | Statement | None,
    application: Application | None,
) -> Sheet:
    """The caller commits."""
    # Two at once could both be the last one there's room for.
    await session.get_one(Profile, user_id, with_for_update=True, populate_existing=True)
    if len(await all_of(session, user_id)) >= MOST_SHEETS:
        raise TooManySheets
    if content is None:
        content = _to_begin_with(kind, (await read_parts(session, user_id)).items)
    job = await session.get_one(Job, application.job_id) if application else None
    sheet = Sheet(
        user_id=user_id,
        kind=kind,
        title=title,
        content=content.model_dump(mode="json"),
        application_id=application.id if application else None,
        company=job.company_name if job else None,
    )
    session.add(sheet)
    await session.flush()
    await session.refresh(sheet)
    if application and (picked := application.pack):
        # What they make for a job goes along, also when they've picked the files themselves.
        application.pack = {**picked, "attachments": [*picked["attachments"], str(sheet.id)]}
    return sheet


def write(sheet: Sheet, title: str | None, content: References | Projects | Statement) -> None:
    """Raises WrongKind. The caller commits."""
    if content.kind != sheet.kind:
        raise WrongKind
    sheet.title, sheet.content = title, content.model_dump(mode="json")


def _to_begin_with(
    kind: SheetKind, items: Collection[ProfileItem]
) -> References | Projects | Statement:
    if kind == "references":
        return References()
    if kind == "statement":
        return Statement(parts=[TextPart()])
    return Projects(
        chosen=[
            ChosenProject(key=key_of(item), name=item.title, tools=tools_in(item))
            for item in items
            if item.kind == "project"
        ][:_TO_BEGIN_WITH]
    )


def has_something(sheet: Sheet) -> bool:
    with suppress(ValueError):
        return not is_empty(content_from(sheet.content))
    return False
