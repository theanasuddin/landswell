"""Keeping what to change on a CV for one job, and what the person says to each change.

The web app and the agent both go through here. Looking for changes is a task of its own that
stores every step, so a page that lost its connection reads the same from the database. What
someone accepted or skipped stays when they ask again.
"""

import logging
import uuid
from collections.abc import Awaitable, Callable, Iterable, Sequence
from dataclasses import asdict, dataclass, replace
from datetime import UTC, datetime
from typing import Literal, Protocol

from sqlalchemy import ColumnElement, cast, func, inspect, select, update
from sqlalchemy.dialects.postgresql import JSONPATH
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from landswell.applications import board
from landswell.core.config import Settings
from landswell.core.live import Live, Tell
from landswell.core.steps import Step
from landswell.cv.by_hand import NoSuchChange, instead, relisted, reworded, taken_off
from landswell.cv.changes import (
    TEXTS,
    Change,
    ChangeState,
    TextKind,
    as_json,
    from_json,
    place_of,
)
from landswell.cv.document import Cv, compose, written_on
from landswell.cv.layers import carried, lines_said, seen_from, with_changes
from landswell.cv.rules import skills_not_shown, those_asked_for
from landswell.cv.skills import best_of
from landswell.cv.starts import Start, changes_in, start_of, versions_of, work_of
from landswell.cv.tailor import MAX_SECONDS, Tailor
from landswell.cv.tailor import Tell as Hears
from landswell.db.models import Application, ApplicationCv, Profile
from landswell.db.usage import Action, give_back
from landswell.letters.sources import BothSides, read_both_sides
from landswell.letters.store import QUIET, EmptyProfile, Problem, StillWriting
from landswell.llm.fair import take_one
from landswell.llm.own import routes_for
from landswell.llm.router import NoModelAvailable, time_for
from landswell.profile.store import ProfileParts, read_parts
from landswell.reading.spelling import is_english

log = logging.getLogger(__name__)


class NoSuchVersion(Exception):
    """They don't have it, or not any more."""


@dataclass(frozen=True)
class Look:
    """The CV for one job as it is now."""

    # None when nobody has asked for changes yet.
    row: ApplicationCv | None
    # Their profile, or a version of it.
    start: Start
    # With every change in its place, and only with those that were accepted.
    marked: Cv
    final: Cv
    # Those that have a place, from the top of the CV to the bottom.
    changes: Sequence[Change]
    # How many skills aren't on either, because the person wants only so many.
    skills_left_out: int
    # What the ad insists on and the profile doesn't show.
    gaps: Sequence[Sequence[str]]
    can_write: bool
    # Whether a model may suggest other words. It writes English, so the CV has to be in it.
    new_wordings: bool

    def count(self, state: ChangeState) -> int:
        return sum(change.state == state for change in self.changes)


@dataclass(frozen=True)
class CvStanding:
    """How far the CV for a job is, for lists of applications."""

    # "open" while there are suggestions that the person hasn't looked at.
    state: Literal["writing", "open", "ready"]
    at: datetime


async def standings(session: AsyncSession, user_id: uuid.UUID) -> dict[uuid.UUID, CvStanding]:
    """How far someone's CVs are, by application. One without changes is only their profile, or a
    version of it."""

    def how_many(state: ChangeState) -> ColumnElement[int]:
        path = cast(f'$[*] ? (@.state == "{state}")', JSONPATH)
        return func.jsonb_array_length(func.jsonb_path_query_array(ApplicationCv.changes, path))

    result = await session.execute(
        select(
            ApplicationCv.application_id,
            ApplicationCv.status,
            how_many("open"),
            how_many("accepted"),
            ApplicationCv.updated_at,
        )
        .join(Application, Application.id == ApplicationCv.application_id)
        .where(Application.user_id == user_id)
    )
    rows = result.all()
    to_look_at = await _to_look_at(session, user_id, [row[0] for row in rows if row[2]])
    found: dict[uuid.UUID, CvStanding] = {}
    for application_id, status, _, accepted, at in rows:
        if status == "writing" and at > datetime.now(UTC) - QUIET:
            found[application_id] = CvStanding("writing", at)
        elif application_id in to_look_at:
            found[application_id] = CvStanding("open", at)
        elif accepted:
            found[application_id] = CvStanding("ready", at)
    return found


async def _to_look_at(
    session: AsyncSession, user_id: uuid.UUID, among: Sequence[uuid.UUID]
) -> set[uuid.UUID]:
    """The applications whose CV still has something to look at, as the page with it says."""
    if not among:
        return set()
    profile = await session.get_one(Profile, user_id)
    parts = await read_parts(session, user_id)
    rows = await session.scalars(
        select(ApplicationCv).where(ApplicationCv.application_id.in_(among))
    )
    begun = {
        version.id: with_changes(profile, parts, changes_in(version))
        for version in await versions_of(session, user_id)
    }
    return {
        row.application_id
        for row in rows
        if any(
            change.state == "open"
            for change in _in_place(
                *(begun.get(row.version_id) if row.version_id else None) or (profile, parts),
                _changes_of(row),
            )
        )
    }


def _in_place(profile: Profile, parts: ProfileParts, changes: Sequence[Change]) -> list[Change]:
    """Without the open ones that lost their place, because the profile has changed. They would
    wait forever."""
    placed = set(compose(profile, parts, changes, marked=True).changes)
    return [change for change in changes if change.state != "open" or change.id in placed]


async def look(session: AsyncSession, application: Application) -> Look:
    """Commits."""
    row = await _find(session, application)
    await session.commit()
    return _look_at(row, *await _begun_from(session, application, row))


type Begun = tuple[BothSides, Start]


async def _begun_from(
    session: AsyncSession, application: Application, row: ApplicationCv | None
) -> Begun:
    """The job and the person, with their profile the way the version has it that this CV began
    from."""
    sides = await read_both_sides(session, application)
    start = await start_of(session, application, row, work_of(sides.job, sides.found))
    if start.version:
        profile, parts = with_changes(sides.profile, sides.parts, changes_in(start.version))
        sides = replace(sides, profile=profile, parts=parts)
    return sides, start


def _look_at(row: ApplicationCv | None, sides: BothSides, start: Start) -> Look:
    changes = _changes_of(row)

    def cv(*, marked: bool) -> Cv:
        found = compose(
            sides.profile, sides.parts, changes, marked=marked,
            language=sides.language, called=sides.called, dates=sides.dates,
        )  # fmt: skip
        return replace(found, asked=those_asked_for(sides.found, found.skills))

    marked = cv(marked=True)
    on_paper = best_of(marked, sides.most_skills)
    by_id = {change.id: change for change in changes}
    return Look(
        row=row,
        start=start,
        marked=replace(marked, skills=on_paper),
        final=cv(marked=False),
        changes=[seen_from(by_id[each], sides.profile, sides.parts) for each in marked.changes],
        skills_left_out=len(marked.skills) - len(on_paper),
        gaps=skills_not_shown(sides.found, sides.person),
        can_write=bool(sides.parts.items),
        new_wordings=is_english(written_on(sides.profile, sides.parts)),
    )


async def _flush(session: AsyncSession, row: ApplicationCv) -> None:
    """Write it down, and read the time that the database sets."""
    await session.flush()
    await session.refresh(row, ["updated_at"])


def _changes_of(row: ApplicationCv | None) -> list[Change]:
    return [from_json(stored) for stored in row.changes] if row else []


async def _find(
    session: AsyncSession, application: Application, *, to_change: bool = False
) -> ApplicationCv | None:
    query = select(ApplicationCv).where(ApplicationCv.application_id == application.id)
    if to_change:
        query = query.with_for_update().execution_options(populate_existing=True)
    row = await session.scalar(query)
    if row and row.status == "writing" and row.updated_at < datetime.now(UTC) - QUIET:
        # The server that was at work on it has stopped.
        await _give_up(session, application.user_id, row, "broke_off")
        await _flush(session, row)
    if row and to_change and row.status == "writing":
        raise StillWriting
    return row


# Looking for changes


async def begin(
    session: AsyncSession, application: Application, *, counts_as: Action = "suggest_cv"
) -> None:
    """Get ready to look for changes. Those that are there stay until there are new ones.
    `application` has to be locked. Commits."""
    row = await _find(session, application, to_change=True)
    sides, start = await _begun_from(session, application, row)
    if not sides.parts.items:
        raise EmptyProfile
    row = row or _new(session, application, start)
    await take_one(session, application.user_id, counts_as)
    row.status, row.steps = "writing", []
    row.problem = row.retry_at = None
    await session.flush()
    await board.see_if_started(session, application)
    await session.commit()


def _new(session: AsyncSession, application: Application, start: Start) -> ApplicationCv:
    row = ApplicationCv(
        application_id=application.id,
        version_id=start.version.id if start.version else None,
        status="ready",
        changes=[],
        steps=[],
    )
    session.add(row)
    return row


class Reader(Protocol):
    """Whoever goes through a CV. What was found counts even when the rest breaks off."""

    changes: list[Change]
    made_by: str | None

    async def look(self) -> None: ...


# Gets the CV and the job, what's settled, and whom to tell after every step.
type Reads = Callable[
    [AsyncSession, uuid.UUID, BothSides, Sequence[Change], Hears], Awaitable[Reader]
]


def write(
    sessions: async_sessionmaker[AsyncSession],
    settings: Settings,
    application_id: uuid.UUID,
    *,
    seconds: float | None = None,
) -> Live:
    """Has a model look for changes, in about so many seconds at most."""

    async def a_model(
        session: AsyncSession,
        user_id: uuid.UUID,
        sides: BothSides,
        settled: Sequence[Change],
        tell: Hears,
    ) -> Tailor:
        routes = await routes_for(session, settings, user_id, "cv")
        return Tailor(
            session, settings, sides, settled=settled, user_id=user_id, tell=tell, routes=routes,
            seconds=seconds or time_for(routes["suggest_cv"], MAX_SECONDS),
        )  # fmt: skip

    return read_by(a_model, sessions, application_id)


def read_by(
    reads: Reads,
    sessions: async_sessionmaker[AsyncSession],
    application_id: uuid.UUID,
    *,
    counts_as: Action = "suggest_cv",
) -> Live:
    """The same for whoever else can go through it."""
    return Live(
        application_id, lambda tell: _write(reads, sessions, application_id, tell, counts_as)
    )


async def _write(
    reads: Reads,
    sessions: async_sessionmaker[AsyncSession],
    application_id: uuid.UUID,
    tell: Tell,
    counts_as: Action,
) -> None:
    async with sessions() as session:
        row = await session.get(ApplicationCv, application_id)
        if row is None:
            return
        before = _changes_of(row)
        application = await session.get_one(Application, application_id)
        user_id = application.user_id

        async def store(steps: Sequence[Step], changes: Sequence[Change]) -> None:
            async with sessions() as other:
                await other.execute(
                    update(ApplicationCv)
                    .where(ApplicationCv.application_id == application_id)
                    .values(
                        steps=[asdict(step) for step in steps],
                        changes=[as_json(each) for each in merged(before, changes, done=False)],
                    )
                )
                await other.commit()
            tell()

        problem: Problem | None = None
        retry_at: datetime | None = None
        found: list[Change] = []
        made_by: str | None = None
        try:
            sides, _ = await _begun_from(session, application, row)
            settled = [change for change in before if change.state != "open"]
            reader = await reads(session, user_id, sides, settled, store)
            try:
                await reader.look()
            finally:
                found, made_by = reader.changes, reader.made_by
        except NoModelAvailable as exc:
            problem = "models_busy" if exc.configured else "models_missing"
            retry_at = exc.retry_at
        except Exception:
            log.exception("Looking at the CV for %s broke off", application_id)
            problem = "broke_off"
    async with sessions() as session:
        # They may have deleted it in the meantime.
        row = await session.get(ApplicationCv, application_id, with_for_update=True)
        if row is None or row.status != "writing":
            return
        row.changes = [as_json(each) for each in merged(before, found, done=problem is None)]
        if problem:
            await _give_up(session, user_id, row, problem, retry_at, counts_as=counts_as)
        else:
            row.status, row.made_by = "ready", made_by
        await session.commit()


async def _give_up(
    session: AsyncSession,
    user_id: uuid.UUID,
    row: ApplicationCv,
    problem: Problem,
    retry_at: datetime | None = None,
    *,
    counts_as: Action = "suggest_cv",
) -> None:
    """Nothing came from a model. What the rules found is there all the same."""
    row.status, row.problem, row.retry_at = "ready", problem, retry_at
    await give_back(session, user_id, counts_as)


def merged(before: Iterable[Change], found: Iterable[Change], *, done: bool) -> list[Change]:
    """What was found, next to what the person has settled. Until it's `done`, texts from the
    last time that are still open stay too: a busy model shouldn't take them away."""
    stay = [
        change for change in before if change.state != "open" or (change.kind in TEXTS and not done)
    ]
    taken = {place_of(change) for change in stay if change.state != "open"}
    new = [change for change in found if place_of(change) not in taken]
    return list({place_of(change): change for change in [*stay, *new]}.values())


# What the person says. Each of these gives the CV as it is after it, and commits. The
# application has to be locked.


async def decide(
    session: AsyncSession, application: Application, change_id: str, state: ChangeState
) -> Look:
    """Accept a change, skip it, or think again. One that they made themselves is gone when
    they skip it."""
    row = await _find(session, application, to_change=True)
    changes = _changes_of(row)
    change = next((each for each in changes if each.id == change_id), None)
    if row is None or change is None:
        raise NoSuchChange
    new = None if change.by_hand and state == "skipped" else replace(change, state=state)
    return await _save(session, application, row, instead(changes, change, new))


async def accept_all(session: AsyncSession, application: Application) -> Look:
    """Every open change but those that only the person can confirm."""
    if (row := await _find(session, application, to_change=True)) is None:
        return await look(session, application)
    changes = [
        replace(change, state="accepted")
        if change.state == "open" and not change.doubts
        else change
        for change in _changes_of(row)
    ]
    return await _save(session, application, row, changes)


async def write_by_hand(
    session: AsyncSession, application: Application, kind: TextKind, line: str, text: str
) -> Look:
    """A headline, a summary or a line in their own words. `line` is what it said before this CV
    was theirs for this job. The CV does without the line when `text` is empty."""
    row, begun = await _to_change(session, application)
    profile, parts = begun[0].profile, begun[0].parts
    changes = reworded(profile, parts, _changes_of(row), kind, line, text)
    return await _save(session, application, row, changes, begun)


async def list_skills(
    session: AsyncSession, application: Application, names: Sequence[str]
) -> Look:
    """These skills, in this order."""
    row, begun = await _to_change(session, application)
    changes = relisted(begun[0].parts, _changes_of(row), names)
    return await _save(session, application, row, changes, begun)


async def leave_out(
    session: AsyncSession, application: Application, entry: str, *, out: bool
) -> Look:
    """Do without a job, a project or a section of their own on this CV, or put it on it."""
    row, begun = await _to_change(session, application)
    profile, parts = begun[0].profile, begun[0].parts
    changes = taken_off(profile, parts, _changes_of(row), entry, out=out)
    return await _save(session, application, row, changes, begun)


async def _to_change(
    session: AsyncSession, application: Application
) -> tuple[ApplicationCv, Begun]:
    row = await _find(session, application, to_change=True)
    begun = await _begun_from(session, application, row)
    return row or _new(session, application, begun[1]), begun


async def _save(
    session: AsyncSession,
    application: Application,
    row: ApplicationCv,
    changes: Sequence[Change],
    begun: Begun | None = None,
) -> Look:
    sides, start = begun or await _begun_from(session, application, row)
    was_open = any(change.state == "open" for change in _changes_of(row))
    row.changes = [as_json(change) for change in _in_place(sides.profile, sides.parts, changes)]
    now = _look_at(row, sides, start)
    await _flush(session, row)
    if was_open and not now.count("open") and now.count("accepted"):
        await board.write_down(session, application, "cv")
    await board.see_if_started(session, application)
    await session.commit()
    return now


async def begin_from(
    session: AsyncSession, application: Application, version_id: uuid.UUID | None
) -> Look:
    """Put this CV on top of a version, or of their profile. What was changed for the job stays,
    as far as it still has a place."""
    versions = await versions_of(session, application.user_id)
    if version_id is not None and version_id not in {version.id for version in versions}:
        raise NoSuchVersion
    row, (_, old) = await _to_change(session, application)
    row.version_id = version_id
    if not row.changes and not row.steps:
        return await _without(session, application, row)
    new = next((version for version in versions if version.id == version_id), None)
    lines = [lines_said(changes_in(each) if each else ()) for each in (old.version, new)]
    # Those without a place on this one are kept too, in case they pick another one again.
    row.changes = [as_json(change) for change in carried(_changes_of(row), *lines)]
    now = _look_at(row, *await _begun_from(session, application, row))
    await _flush(session, row)
    await session.commit()
    return now


async def start_over(session: AsyncSession, application: Application) -> Look:
    """Forget every change. The CV is what it began from again."""
    if (row := await _find(session, application, to_change=True)) is None:
        return await look(session, application)
    row.changes, row.steps, row.made_by = [], [], None
    row.problem = row.retry_at = None
    return await _without(session, application, row)


async def _without(session: AsyncSession, application: Application, row: ApplicationCv) -> Look:
    """A CV without changes needs no row, unless they picked another start than it'd have by
    itself."""
    _, by_itself = await _begun_from(session, application, None)
    if row.version_id != (by_itself.version.id if by_itself.version else None):
        return await _save(session, application, row, [])
    if inspect(row).persistent:
        await session.delete(row)
    else:
        session.expunge(row)
    await session.flush()
    await board.see_if_started(session, application)
    await session.commit()
    return await look(session, application)
