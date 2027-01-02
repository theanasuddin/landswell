"""A look at Mira's CV for one job, which visitors of the demo can watch.

A model does it once the way it does it for everyone, and its new wordings are kept. What our own
rules suggest beside them, such as which skills come first, is worked out again for each visitor,
because it goes by what's on the profile now and by what they've settled already.
"""

import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from landswell.core.config import Settings
from landswell.core.steps import Step
from landswell.cv.changes import TEXTS, Change, as_json, from_json, new_id, place_of
from landswell.cv.rules import suggest
from landswell.cv.tailor import Tailor, Tell
from landswell.db.models import Application, DemoRun
from landswell.demo import NotKept
from landswell.demo.playback import Recorder, keep, last_steps, show, went_wrong
from landswell.demo.story import HARBOURS
from landswell.demo.versions import CV_VERSION
from landswell.demo.visitors import application_for, own_copy
from landswell.letters.sources import BothSides, read_both_sides
from landswell.llm.router import ROUTES

FOR = HARBOURS.company
GOAL = f"The CV for {FOR}"
GETS_OLD = timedelta(days=30)
# With fewer new wordings than this there's not much to see.
FEWEST = 2


# Recording


async def is_due(session: AsyncSession, now: datetime | None = None) -> bool:
    kept = await session.get(DemoRun, GOAL)
    old = (now or datetime.now(UTC)) - GETS_OLD
    return kept is None or kept.story != CV_VERSION or kept.made_at < old


async def record_look(sessions: async_sessionmaker[AsyncSession], settings: Settings) -> None:
    """Have a model go through her CV, and keep how that went. Raises NotKept when it can't be
    shown, and NoModelAvailable. Then the one before stays."""
    recorder = Recorder()

    async def listen(steps: Sequence[Step], _: Sequence[Change]) -> None:
        await recorder.listen(steps)

    async with own_copy(sessions) as user_id, sessions() as session:
        application = await application_for(session, user_id, FOR)
        if application is None:
            raise NotKept(f"She has nothing on her board for {FOR}.")
        sides = await read_both_sides(session, application)
        tailor = Tailor(session, settings, sides, tell=listen)
        await tailor.look()
    worded = [change for change in tailor.changes if change.kind in TEXTS]
    made_by = tailor.made_by or ""
    if wrong := _not_for_show(worded, made_by, tailor.steps):
        raise NotKept(f"The CV: {wrong}")
    await keep(
        sessions,
        GOAL,
        frames=recorder.frames,
        story=CV_VERSION,
        answer={"text": "", "jobs": [], "changes": [as_json(change) for change in worded]},
        models=[made_by],
        milliseconds=sum(step.milliseconds for step in tailor.steps),
    )


def _not_for_show(worded: Sequence[Change], made_by: str, steps: Iterable[Step]) -> str | None:
    if len(worded) < FEWEST:
        return f"{len(worded)} new wordings."
    if made_by.split(" on ")[0] != ROUTES["suggest_cv"][0].short_name:
        return f"They're by {made_by}."
    return went_wrong(steps)


# Playing back


async def on_show(session: AsyncSession, visitor: uuid.UUID) -> Application | None:
    """The application whose CV they can watch a model go through. None when there's no recording
    yet, or when they've taken the job off their board."""
    if not await session.scalar(select(exists().where(DemoRun.goal == GOAL))):
        return None
    return await application_for(session, visitor, FOR)


@dataclass
class Again:
    """Goes through a visitor's CV the way a model went through hers."""

    session: AsyncSession
    sides: BothSides
    settled: Sequence[Change]
    tell: Tell
    changes: list[Change] = field(default_factory=list)
    made_by: str | None = None

    async def look(self) -> None:
        sides = self.sides
        kept = await self.session.get_one(DemoRun, GOAL)
        ours = suggest(
            sides.found,
            sides.person,
            sides.profile,
            sides.parts,
            self.settled,
            pages=sides.pages,
            most_skills=sides.most_skills,
        )
        taken = {place_of(change) for change in self.settled}
        frames, steps = kept.frames, last_steps(kept)
        worded, models = kept.answer["changes"], kept.models
        # The database has others to serve in the meantime.
        await self.session.commit()

        async def listen(steps: Sequence[Step]) -> None:
            await self.tell(steps, self.changes)

        await show(frames, listen)
        theirs = [from_json(stored | {"id": new_id()}) for stored in worded]
        self.changes = [*(each for each in theirs if place_of(each) not in taken), *ours]
        self.made_by = models[0]
        await self.tell(steps, self.changes)


async def play(
    session: AsyncSession, _: uuid.UUID, sides: BothSides, settled: Sequence[Change], tell: Tell
) -> Again:
    return Again(session, sides, settled, tell)
