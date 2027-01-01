"""Documents that people make here besides a CV and letters: a list of references, a sheet with
their projects, and texts such as a research plan."""

import uuid
from base64 import b64encode
from collections.abc import Collection
from typing import Annotated

from fastapi import APIRouter, Depends, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.api.files import A_FILE, FileFormat, file_of, set_in_type
from landswell.api.problems import LIMIT, NONE, NOT_NOW, in_plain_words
from landswell.api.schemas import (
    ERROR_RESPONSES,
    ProjectToPickOut,
    SheetForOut,
    SheetIn,
    SheetNewIn,
    SheetOut,
    SheetPageOut,
    SheetPagesOut,
    SheetsOut,
    SheetStartOut,
)
from landswell.applications import board
from landswell.attachments.advice import called
from landswell.attachments.kinds import file_names, label
from landswell.core.auth import CurrentUserDep
from landswell.core.db import SessionDep
from landswell.cv.changes import key_of
from landswell.cv.document import language_written
from landswell.cv.wording import WORDINGS
from landswell.db import repositories
from landswell.db.models import Application, Job, Sheet
from landswell.letters.text import as_people_say
from landswell.profile.store import read_parts
from landswell.sheets import store
from landswell.sheets.paper import KINDS, says, tools_in
from landswell.sheets.shapes import content_from
from landswell.sheets.starts import STARTS
from landswell.typeset.pages import pictures
from landswell.typeset.store import read_choices, sheet_for
from landswell.typeset.tex import left_out

router = APIRouter(prefix="/sheets", tags=["sheets"], responses=ERROR_RESPONSES)


async def _mine(sheet_id: uuid.UUID, user: CurrentUserDep, session: SessionDep) -> Sheet:
    with in_plain_words():
        return await store.find(session, user.id, sheet_id)


async def _mine_to_change(sheet_id: uuid.UUID, user: CurrentUserDep, session: SessionDep) -> Sheet:
    with in_plain_words():
        return await store.find(session, user.id, sheet_id, to_change=True)


type Mine = Annotated[Sheet, Depends(_mine)]
type MineToChange = Annotated[Sheet, Depends(_mine_to_change)]


async def _out(
    session: AsyncSession, user: CurrentUserDep, sheets: Collection[Sheet]
) -> list[SheetOut]:
    profile = await repositories.get_or_create_profile(session, user.id, user.email)
    parts = await read_parts(session, user.id)
    written = language_written(profile, parts)
    design = (await read_choices(session, user.id)).design(written)
    names = file_names(
        profile.full_name or "",
        [called(sheet, for_whom=design.file_names != "short") for sheet in sheets],
        written,
    )
    rows = await session.execute(
        select(Application.id, Job.title)
        .join(Job, Job.id == Application.job_id)
        .where(Application.id.in_([each.application_id for each in sheets if each.application_id]))
    )
    jobs = {application: title for application, title in rows}
    return [
        SheetOut(
            id=sheet.id,
            kind=sheet.kind,  # type: ignore[arg-type]
            title=sheet.title,
            label=label(called(sheet), written),
            name=name,
            made_for=SheetForOut(
                application=sheet.application_id,
                job=jobs.get(sheet.application_id) if sheet.application_id else None,
                company=as_people_say(sheet.company),
            )
            if sheet.company
            else None,
            is_empty=not store.has_something(sheet),
            says=says(content_from(sheet.content), parts.items),
            updated_at=sheet.updated_at,
        )
        for sheet, name in zip(sheets, names, strict=True)
    ]


async def _page(session: AsyncSession, user: CurrentUserDep, sheet: Sheet) -> SheetPageOut:
    (out,) = await _out(session, user, [sheet])
    profile = await repositories.get_or_create_profile(session, user.id, user.email)
    parts = await read_parts(session, user.id)
    written = language_written(profile, parts)
    design = (await read_choices(session, user.id)).design(written)
    words = WORDINGS[design.language or written]
    return SheetPageOut(
        **out.model_dump(),
        content=content_from(sheet.content),
        to_pick=[
            ProjectToPickOut(
                key=key_of(item),
                kind=item.kind,  # type: ignore[arg-type]
                name=item.title,
                about=item.organization or "",
                when=words.dates(
                    item.start_date, item.end_date, bool(item.is_current), design.dates
                ),
                points=item.highlights,
                tools=tools_in(item),
            )
            for kind in KINDS
            for item in parts.items
            if item.kind == kind
        ]
        if sheet.kind == "projects"
        else [],
    )


@router.get("")
async def list_sheets(user: CurrentUserDep, session: SessionDep) -> SheetsOut:
    """What they worked on last comes first."""
    sheets = await store.all_of(session, user.id)
    profile = await repositories.get_or_create_profile(session, user.id, user.email)
    written = language_written(profile, await read_parts(session, user.id))
    return SheetsOut(
        items=await _out(session, user, sheets),
        at_most=store.MOST_SHEETS,
        starts=[
            SheetStartOut(title=start.title, headings=list(start.headings))
            for start in STARTS[written]
        ],
    )


@router.post("", status_code=201, responses={**NONE, **NOT_NOW})
async def make_sheet(body: SheetNewIn, user: CurrentUserDep, session: SessionDep) -> SheetPageOut:
    await repositories.get_or_create_profile(session, user.id, user.email)
    with in_plain_words():
        application = (
            await board.find(session, user.id, body.application) if body.application else None
        )
        sheet = await store.create(
            session, user.id, body.kind, body.title, body.content, application
        )
    await session.commit()
    return await _page(session, user, sheet)


@router.get("/{sheet_id}", responses=NONE)
async def read_sheet(sheet: Mine, user: CurrentUserDep, session: SessionDep) -> SheetPageOut:
    return await _page(session, user, sheet)


@router.put("/{sheet_id}", responses={**NONE, **NOT_NOW})
async def save_sheet(
    body: SheetIn, sheet: MineToChange, user: CurrentUserDep, session: SessionDep
) -> SheetPageOut:
    with in_plain_words():
        store.write(sheet, body.title, body.content)
    await session.commit()
    await session.refresh(sheet)
    return await _page(session, user, sheet)


@router.delete("/{sheet_id}", status_code=204, responses=NONE)
async def delete_sheet(sheet: MineToChange, session: SessionDep) -> None:
    await session.delete(sheet)
    await session.commit()


@router.get("/{sheet_id}/pages", responses={**NONE, **LIMIT})
async def show_sheet(sheet: Mine, session: SessionDep) -> SheetPagesOut:
    """What it looks like, in the design of their CV."""
    paper = await sheet_for(session, sheet)
    design = (await read_choices(session, sheet.user_id)).design(paper.written)
    printed = (await set_in_type(session, sheet.user_id, paper, design)).printed
    return SheetPagesOut(
        pages=[b64encode(page).decode() for page in await pictures(printed.pdf)],
        left_out=left_out(paper, design),
    )


@router.get(
    "/{sheet_id}/file/{format}",
    response_class=Response,
    responses={**NONE, **LIMIT, **A_FILE},
)
async def download_sheet(format: FileFormat, sheet: Mine, session: SessionDep) -> Response:
    return await file_of(session, sheet.user_id, await sheet_for(session, sheet), format)
