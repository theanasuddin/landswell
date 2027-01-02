"""Answers to what an employer's form asks, which visitors of the demo can watch being written.

They're for the job that has the recorded letter (see letter.py), and made the same way: a model
writes each once, and it's kept when the checks have nothing to say about it. Where a model would
have to ask Mira first, she has said something already.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from landswell.core.config import Settings
from landswell.core.steps import TellSteps
from landswell.db.models import Application, ApplicationText, DemoRun
from landswell.demo import DEMO_PERSON, NotKept
from landswell.demo.letter import is_by_the_best, kept_as, marks_in, written_then
from landswell.demo.playback import Recorder, keep, show, went_wrong
from landswell.demo.story import FORMS, HARBOURS, HER_ANSWERS
from landswell.demo.versions import answer_version
from landswell.demo.visitors import application_for, own_copy
from landswell.letters.questions import only_they_know
from landswell.letters.review import review
from landswell.letters.sources import BothSides, read_both_sides
from landswell.letters.write import Writer, Written
from landswell.voice.voice import VoiceName

FOR = HARBOURS.company
# She has written enough herself for answers that sound like her.
TONE: VoiceName = "own"
GETS_OLD = timedelta(days=30)


@dataclass(frozen=True)
class Ask:
    """A question in the form, and what Mira says to it before anyone writes."""

    question: str
    max_chars: int | None = None
    own_words: str | None = None

    @property
    def goal(self) -> str:
        """What its answer is kept under."""
        return f"The answer for {FOR}: {self.question}"

    @property
    def version(self) -> str:
        return answer_version(self.question, self.max_chars, self.own_words)


ASKS = tuple(
    Ask(field.asked, field.max_chars, HER_ANSWERS.get(field.asked))
    for field in FORMS[FOR].fields
    if field.kind == "long" and not only_they_know(field.asked)
)


# Recording


async def answers_to_record(session: AsyncSession, now: datetime | None = None) -> list[Ask]:
    """Those without a recording, or with one that we wouldn't get like this today."""
    old = (now or datetime.now(UTC)) - GETS_OLD
    kept = await _kept(session)
    application = await application_for(session, DEMO_PERSON, FOR)
    sides = await read_both_sides(session, application) if application else None

    def is_due(ask: Ask) -> bool:
        there = kept.get(ask)
        if there is None or there.story != ask.version or there.made_at < old:
            return True
        # The checks may have learned something since.
        return sides is not None and _not_for_show(written_then(there), sides, ask) is not None

    return [ask for ask in ASKS if is_due(ask)]


async def _kept(session: AsyncSession) -> dict[Ask, DemoRun]:
    goals = {ask.goal: ask for ask in ASKS}
    rows = await session.scalars(select(DemoRun).where(DemoRun.goal.in_(goals)))
    return {goals[row.goal]: row for row in rows}


async def record_answer(
    sessions: async_sessionmaker[AsyncSession], settings: Settings, ask: Ask
) -> None:
    """Have it written, and keep how that went. Raises NotKept when it can't be shown, and
    NoModelAvailable. Then the one before stays."""
    recorder = Recorder()
    async with own_copy(sessions) as user_id, sessions() as session:
        application = await application_for(session, user_id, FOR)
        if application is None:
            raise NotKept(f"She has nothing on her board for {FOR}.")
        sides = await read_both_sides(session, application)
        grounds = sides.grounds.with_own_words(ask.own_words)
        writer = Writer(session, settings, grounds, tell=recorder.listen, voice=sides.voice(TONE))
        written = await writer.answer(ask.question, max_chars=ask.max_chars)
    if wrong := _not_for_show(written, sides, ask):
        raise NotKept(f"{ask.question} {wrong}")
    await keep(
        sessions,
        ask.goal,
        frames=recorder.frames,
        story=ask.version,
        answer=kept_as(written),
        models=[written.made_by],
        milliseconds=sum(step.milliseconds for step in written.steps),
    )


def _not_for_show(written: Written, sides: BothSides, ask: Ask) -> str | None:
    if not written.body:
        return f"It asks: {written.asks}"
    grounds = sides.grounds.with_own_words(ask.own_words).with_question(ask.question)
    found = review(written.body, grounds, named=written.named, voice=sides.voice(TONE))
    if marked := marks_in(found):
        return marked
    if ask.max_chars and len(written.body) > ask.max_chars:
        return f"The answer has {len(written.body)} characters."
    if not is_by_the_best(written):
        return f"The answer is by {written.made_by}."
    return went_wrong(written.steps)


# Playing back


@dataclass(frozen=True)
class OnShow:
    """An answer that they can watch being written, and how many characters it has."""

    ask: Ask
    chars: int

    @property
    def question(self) -> str:
        return self.ask.question

    @property
    def own_words(self) -> str | None:
        return self.ask.own_words

    def fits(self, text: ApplicationText) -> bool:
        """They may have changed the question, or how much room there is."""
        return text.question == self.question and (text.max_chars or self.chars) >= self.chars


async def on_show(session: AsyncSession, application: Application) -> Sequence[OnShow]:
    """Those for one application of a visitor, in the order of the form."""
    there = await application_for(session, application.user_id, FOR)
    if there is None or there.id != application.id:
        return ()
    kept: Mapping[Ask, DemoRun] = await _kept(session)
    return [OnShow(ask, len(kept[ask].answer["text"])) for ask in ASKS if ask in kept]


async def play(
    session: AsyncSession, _application: Application, text: ApplicationText, tell: TellSteps
) -> Written:
    """Answers a visitor's question the way it was answered before."""
    ask = next(ask for ask in ASKS if ask.question == text.question)
    kept = await session.get_one(DemoRun, ask.goal)
    written, frames = written_then(kept), kept.frames
    # The database has others to serve in the meantime.
    await session.commit()
    await show(frames, tell)
    return written
