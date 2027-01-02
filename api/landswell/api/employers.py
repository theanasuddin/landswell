"""Employers: what's known about each one, what somebody adds themselves, and their jobs there."""

import uuid
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass
from typing import Annotated

from fastapi import APIRouter, Depends, File, Path, Request, UploadFile
from fastapi.sse import EventSourceResponse
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.api.adding import OutsideDep
from landswell.api.job_views import summary
from landswell.api.problems import LIMIT, NONE, NOT_NOW, in_plain_words
from landswell.api.schemas import (
    ERROR_RESPONSES,
    EmployerJobsOut,
    EmployerLinkIn,
    EmployerNoteOut,
    EmployerSourceOut,
    KnownEmployerOut,
    OwnWordsIn,
    ReadingStepOut,
    RegisteredOut,
    StrikeIn,
)
from landswell.core.auth import CurrentUserDep, not_in_the_demo
from landswell.core.db import SessionDep
from landswell.core.errors import ApiError
from landswell.core.live import Live
from landswell.core.words import name_of
from landswell.db import repositories
from landswell.db.models import IS_SITE, Application, Company, EmployerSource, Job
from landswell.db.usage import left_today
from landswell.demo import DEMO_PERSON
from landswell.employers import service, store
from landswell.employers.names import names_with, shown_host
from landswell.employers.register import Registered
from landswell.jobs.search import JobRow, read_viewer, select_jobs

router = APIRouter(tags=["employers"], responses=ERROR_RESPONSES)

MOST_JOBS = 60
# Vercel lets no more than 4.5 MB through.
MOST_BYTES = 4_000_000
NO_MODELS = not_in_the_demo(
    "A model reads these pages and writes the notes, and the demo asks none. What you write "
    "yourself about an employer works here as well."
)


@dataclass(frozen=True)
class Theirs:
    """An employer that this person can look at."""

    user_id: uuid.UUID
    key: str
    # The name the way their ads write it.
    name: str
    # All the ways they do.
    names: tuple[str, ...]


async def _theirs(
    key: Annotated[str, Path(pattern=r"^[a-z0-9-]{1,80}$")],
    user: CurrentUserDep,
    session: SessionDep,
) -> Theirs:
    """One with a job that they can see, or about whom they've added something."""
    if names := await names_with(session, user.id, key):
        return Theirs(user.id, key, names[0], tuple(names))
    if name := await store.name_of_mine(session, user.id, key):
        return Theirs(user.id, key, name, (name,))
    raise ApiError(404, "not_found", "We don't know an employer with this address.")


type Employer = Annotated[Theirs, Depends(_theirs)]


@router.get("/employers/{key}", responses=NONE)
async def read_employer(employer: Employer, session: SessionDep) -> KnownEmployerOut:
    """What's known about them, with the sources."""
    return await _out(session, employer)


@router.get("/employers/{key}/jobs", responses=NONE)
async def list_their_jobs(employer: Employer, session: SessionDep) -> EmployerJobsOut:
    """Their open jobs, and those that the person has saved."""
    rows = await session.execute(
        select_jobs(employer.user_id)
        .where(
            Job.company_name.in_(employer.names),
            or_(Job.closed_at.is_(None), Application.id.is_not(None)),
        )
        # The person's own come first.
        .order_by(Application.id.is_(None), Job.closed_at.is_not(None), Job.listed_at.desc())
        .limit(MOST_JOBS)
    )
    viewer = await read_viewer(session, employer.user_id)
    return EmployerJobsOut(items=[summary(JobRow(*row), viewer) for row in rows])


# Reading up


async def _begun(
    employer: Employer, session: SessionDep, request: Request, outside: OutsideDep
) -> AsyncIterator[Live]:
    with in_plain_words():
        hints = await service.begin(session, employer.user_id, employer.name)
    state = request.app.state
    async with service.read_up(
        state.sessionmaker, state.settings, employer.user_id, hints, outside
    ) as live:
        yield live


@router.post(
    "/employers/{key}/read-up",
    response_class=EventSourceResponse,
    responses={**NONE, **NOT_NOW, **LIMIT},
    dependencies=[NO_MODELS],
)
async def read_up(
    live: Annotated[Live, Depends(_begun)], employer: Employer, request: Request
) -> AsyncIterator[KnownEmployerOut]:
    """Have an agent read up on them. The answer is a stream: everything about them again after
    every step. The notes are for everyone who looks at this employer.

    Closing the stream doesn't stop it. GET the employer to see how it went.
    """
    async for _ in live.changes():
        async with request.app.state.sessionmaker() as session:
            yield await _out(session, employer)


# What someone adds


@router.put("/employers/{key}/own", responses=NONE)
async def write_own_words(
    body: OwnWordsIn, employer: Employer, user: CurrentUserDep, session: SessionDep
) -> KnownEmployerOut:
    """What they know themselves, such as what a recruiter told them."""
    await repositories.get_or_create_profile(session, user.id, user.email)
    await store.say_yourself(session, user.id, employer.name, body.text)
    await session.commit()
    return await _out(session, employer)


@router.post(
    "/employers/{key}/links", responses={**NONE, **NOT_NOW, **LIMIT}, dependencies=[NO_MODELS]
)
async def add_link(
    body: EmployerLinkIn,
    employer: Employer,
    user: CurrentUserDep,
    session: SessionDep,
    request: Request,
    outside: OutsideDep,
) -> KnownEmployerOut:
    """Notes from a page that they know of, for them alone."""
    await repositories.get_or_create_profile(session, user.id, user.email)
    state = request.app.state
    with in_plain_words():
        await service.add_link(
            state.sessionmaker, state.settings, user.id, employer.name, body.url, outside
        )
    return await _out(session, employer)


@router.post(
    "/employers/{key}/files", responses={**NONE, **NOT_NOW, **LIMIT}, dependencies=[NO_MODELS]
)
async def add_file(
    file: Annotated[UploadFile, File()],
    employer: Employer,
    user: CurrentUserDep,
    session: SessionDep,
    request: Request,
) -> KnownEmployerOut:
    """The same for a file, such as a brochure. Its text is kept, the file isn't."""
    await repositories.get_or_create_profile(session, user.id, user.email)
    content = await file.read(MOST_BYTES + 1)
    if len(content) > MOST_BYTES:
        raise ApiError(422, "file_too_large", "That's over 4 MB. Try a smaller file.")
    state = request.app.state
    with in_plain_words():
        await service.add_file(
            state.sessionmaker, state.settings, user.id, employer.name,
            name_of(file)[-120:] or "A file", content,
        )  # fmt: skip
    return await _out(session, employer)


@router.delete("/employers/{key}/sources/{source_id}", responses=NONE)
async def take_away_source(
    source_id: uuid.UUID, employer: Employer, session: SessionDep
) -> KnownEmployerOut:
    """A link or a file of their own, and the notes from it."""
    source = await store.own_source(session, employer.user_id, employer.key, source_id)
    if source is None:
        raise ApiError(404, "not_found", "We couldn't find that link or file.")
    await session.delete(source)
    await session.commit()
    return await _out(session, employer)


@router.put("/employers/{key}/notes/{note_id}", responses=NONE)
async def strike_note(
    note_id: uuid.UUID, body: StrikeIn, employer: Employer, session: SessionDep
) -> KnownEmployerOut:
    """Cross out a note that's wrong or of no use, or bring it back. Others still see it."""
    known = await store.read_known(session, employer.user_id, employer.name)
    if not await store.strike(session, employer.user_id, known, note_id, out=body.struck):
        raise ApiError(404, "not_found", "That note has changed meanwhile. Have another look.")
    await session.commit()
    return await _out(session, employer)


async def _out(session: AsyncSession, employer: Theirs) -> KnownEmployerOut:
    # A note that was written a moment ago isn't in this session yet.
    session.expire_all()
    known = await store.read_known(session, employer.user_id, employer.name)
    row = known.employer
    return KnownEmployerOut(
        key=employer.key,
        name=employer.name,
        website=(row.website if row else None) or await _website(session, employer.names),
        made_up=await _is_made_up(session, employer.names),
        registered=_registered(row.registered) if row and row.registered else None,
        notes=[
            EmployerNoteOut(
                id=each.note.id,
                about=each.note.about,  # type: ignore[arg-type]
                says=each.note.says,
                quote=each.note.quote,
                source_id=each.source.id,
                struck=each.struck,
            )
            for each in known.notes
        ],
        sources=_sources(known.sources),
        own_words=known.own_words,
        read_at=row.read_at if row else None,
        being_read=known.is_being_read,
        problem=row.problem if row else None,
        steps=[ReadingStepOut(**step) for step in row.steps] if row else [],
        readings_left=await left_today(session, employer.user_id, "read_up"),
    )


async def _website(session: AsyncSession, names: Sequence[str]) -> str | None:
    """From their job board, until somebody has read up on them."""
    return await session.scalar(
        select(Company.website)
        .join(Job, Job.company_id == Company.id)
        .where(Job.company_name.in_(names), Company.website.is_not(None), ~IS_SITE)
        .limit(1)
    )


async def _is_made_up(session: AsyncSession, names: Sequence[str]) -> bool:
    here = Job.company_name.in_(names)
    there = await session.scalar(
        select(Job.id).where(here, Job.added_by.is_distinct_from(DEMO_PERSON)).limit(1)
    )
    made_up = select(Job.id).where(here, Job.added_by == DEMO_PERSON).limit(1)
    return there is None and await session.scalar(made_up) is not None


def _registered(found: dict[str, object]) -> RegisteredOut:
    company = Registered(**found)  # type: ignore[arg-type]
    return RegisteredOut(
        number=company.number,
        name=company.name,
        url=company.url,
        since=company.since,
        town=company.town,
        does=company.does,
        trouble=company.trouble,
    )


_PLACES = {"wikipedia": "Wikipedia", "register": "Business register"}


def _sources(rows: Sequence[EmployerSource]) -> list[EmployerSourceOut]:
    return [
        EmployerSourceOut(
            id=each.id,
            kind=each.kind,  # type: ignore[arg-type]
            title=each.title or shown_host(each.url or ""),
            place=_PLACES.get(each.kind) or (shown_host(each.url) if each.url else None),
            url=each.url,
            published_on=each.published_on,
            read_at=each.read_at,
            mine=each.user_id is not None,
        )
        for each in rows
        if each.kind != "own"
    ]
