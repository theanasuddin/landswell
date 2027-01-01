"""Emails to employers: beginning one, who it goes to, and what follows once the person has sent it.

An email is a text of an application like a letter is, so the checks, the edits and the versions
are those of `landswell.letters.store`. Nothing is sent from here.
"""

from collections.abc import Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.applications import board
from landswell.attachments.pack import CV, LETTER, pack_for
from landswell.core.workdays import workday
from landswell.db.models import (
    Application,
    ApplicationEvent,
    ApplicationText,
    Job,
    JobRequirements,
)
from landswell.employers.names import key_for
from landswell.interviews.asking import questions_for_them
from landswell.interviews.planned import all_of
from landswell.letters import store as texts
from landswell.letters.sources import BothSides
from landswell.letters.text import as_people_say
from landswell.outreach import people
from landswell.outreach.offers import Earlier, Offer, offers
from landswell.outreach.people import Person
from landswell.outreach.plain import Recipient, bye, hello, plain, subject_of
from landswell.outreach.purposes import ANSWER_IN, TAKES_WORDS, Purpose

# More emails than this about one job are rare, and worth a second thought.
MOST_EMAILS = 20
MOST_QUESTIONS = 4
# A move this close to sending an email came with it.
TOGETHER = timedelta(seconds=10)


class NothingToSay(Exception):
    """A question needs to be asked by somebody."""


class TooManyEmails(Exception):
    """One application has room for MOST_EMAILS."""


class NotSent(Exception):
    """They haven't said that they sent it."""


@dataclass(frozen=True)
class Contacts:
    """Who there is to write to, and what about."""

    people: tuple[Person, ...]
    offers: tuple[Offer, ...]
    # What the ad leaves open, to ask before they apply.
    questions: tuple[str, ...]


async def contacts_for(
    session: AsyncSession, application: Application, sides: BothSides
) -> Contacts:
    assert sides.now is not None
    needs = await session.get(JobRequirements, application.job_id)
    there = await session.scalars(
        select(ApplicationText).where(
            ApplicationText.application_id == application.id, ApplicationText.kind == "email"
        )
    )
    earlier = [
        Earlier(each.purpose, each.created_at, each.sent_at)  # type: ignore[arg-type]
        for each in there
    ]
    known = people.put_together(
        await people.written_down(session, application.user_id, key_for(sides.job.company_name)),
        people.in_the_ad(sides.job, needs),
        people.at_interviews(await all_of(session, application.id)),
    )
    asked = [each.question for each in questions_for_them(sides)][:MOST_QUESTIONS]
    return Contacts(known, tuple(offers(sides.now, known, earlier)), tuple(asked))


async def begin(
    session: AsyncSession,
    application: Application,
    sides: BothSides,
    purpose: Purpose,
    *,
    to: Recipient | None = None,
    said: str | None = None,
    agrees: bool = True,
) -> ApplicationText:
    """An email in plain words, which is there at once. `application` has to be locked. The caller
    commits."""
    assert sides.now is not None
    if purpose in TAKES_WORDS and not (said or "").strip():
        raise NothingToSay
    there = await session.scalar(
        select(func.count()).where(
            ApplicationText.application_id == application.id, ApplicationText.kind == "email"
        )
    )
    if (there or 0) >= MOST_EMAILS:
        raise TooManyEmails
    voice = sides.voice()
    attached = await _attached(session, application) if purpose == "application" else []
    paragraphs, ours = plain(purpose, sides.now, voice, said, agrees=agrees, attached=attached)
    text = texts.new_text(application, "email")
    text.purpose, text.own_words, text.tone = purpose, said, voice.name
    text.subject = subject_of(purpose, sides.now)
    text.recipient = asdict(to) if to else None
    text.body = "\n\n".join([hello(to, sides.now, voice), *paragraphs, bye(sides.now, voice)])
    # Our own sentences need no second look.
    found = [each for each in texts.look_over(text, sides).sentences if each.text in ours]
    text.vouched = [each.text for each in found if each.doubts]
    text.kept = [each.text for each in found if each.habits or each.typos]
    session.add(text)
    await session.flush()
    await board.see_if_started(session, application)
    return text


async def _attached(session: AsyncSession, application: Application) -> list[str]:
    called = {CV: "CV", LETTER: "letter"}
    pack = await pack_for(session, application)
    return [called.get(part.key, part.label) for part in pack.goes_out]


def address(text: ApplicationText, sides: BothSides, to: Recipient | None, subject: str) -> None:
    """Who it goes to and what stands above it. The greeting follows, unless they've written one of
    their own."""
    assert sides.now is not None
    voice = texts.voice_of(text, sides)
    before = hello(texts.recipient_of(text), sides.now, voice)
    first, _, rest = text.body.partition("\n")
    text.recipient, text.subject = asdict(to) if to else None, subject
    if first.strip() == before:
        texts.change(text, f"{hello(to, sides.now, voice)}\n{rest}")


# Sending, which happens in their own mail program


async def mark_sent(
    session: AsyncSession, application: Application, text: ApplicationText, *, today: date
) -> None:
    """They say that it's on its way. It goes into the history, the application moves along when
    the email does that, and there's a day to look for an answer. The caller commits."""
    if text.sent_at:
        return
    text.sent_at = datetime.now(UTC)
    company = await _employer(session, application)
    if (to := texts.recipient_of(text)) and (to.name or to.email):
        known = Person("own", to.name, to.role, to.email, to.phone)
        await people.remember(session, application.user_id, key_for(company), known)
    await board.write_down(session, application, "email", happened_with(text))
    if text.purpose == "application" and application.stage == "saved":
        await board.move(session, application, "applied", today=today)
    elif text.purpose == "withdraw" and application.stage != "closed":
        await board.move(session, application, "closed", "withdrawn", today=today)
    days = ANSWER_IN.get(text.purpose)  # type: ignore[arg-type]
    free = application.next_step is None or (application.next_on or today) <= today
    if days and free and application.stage != "closed":
        look = workday(today + timedelta(days=days))
        await board.plan(session, application, _look_for(text, company), look)


async def mark_unsent(
    session: AsyncSession, application: Application, text: ApplicationText, *, today: date
) -> None:
    """It hasn't gone out after all. What came with it goes too. The caller commits."""
    if text.sent_at is None:
        raise NotSent
    sent_at, text.sent_at = text.sent_at, None
    history = await board.history(session, application)
    event = next((e for e in history if e.kind == "email" and e.text == happened_with(text)), None)
    if event:
        await session.delete(event)
    if application.next_step == _look_for(text, await _employer(session, application)):
        application.next_step = application.next_on = None
    moves = [each for each in history if each.kind == "stage"]
    if _came_with(text, sent_at, moves):
        before = moves[1]
        await board.move(session, application, before.stage, before.outcome, today=today)  # type: ignore[arg-type]
    await session.flush()
    await board.see_if_started(session, application)


def _came_with(text: ApplicationText, sent_at: datetime, moves: Sequence[ApplicationEvent]) -> bool:
    """Whether the last move was the email's doing."""
    to = {"application": "applied", "withdraw": "closed"}.get(text.purpose or "")
    return len(moves) > 1 and moves[0].stage == to and abs(moves[0].at - sent_at) < TOGETHER


async def _employer(session: AsyncSession, application: Application) -> str:
    return (await session.get_one(Job, application.job_id)).company_name


def happened_with(text: ApplicationText) -> str:
    """For the history: "Asked Petra Salo how it's going"."""
    to = texts.recipient_of(text)
    who = (to and to.name) or "them"
    said: dict[str, str] = {
        "question": f"Asked {who} about the job",
        "application": "Sent the application by email",
        "note": f"Wrote {who} a note",
        "follow_up": f"Asked {who} how it's going",
        "invitation": "Answered the invitation",
        "thanks": f"Thanked {who} for the interview",
        "feedback": f"Asked {who} what decided it",
        "withdraw": "Took the application back",
        "other": f"Wrote to {who}: {text.subject}",
    }
    return said[text.purpose or "other"]


def _look_for(text: ApplicationText, company: str) -> str:
    to = texts.recipient_of(text)
    return f"See if {(to and to.name) or as_people_say(company)} has answered"
