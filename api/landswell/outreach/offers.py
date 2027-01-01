"""Which emails make sense for an application right now, and why. Rules decide that, and the
person can write any of them whenever they like."""

from collections.abc import Collection, Iterator, Sequence
from dataclasses import dataclass
from datetime import date, datetime

from landswell.outreach.people import Person
from landswell.outreach.purposes import Purpose
from landswell.outreach.situation import Situation, on

# Somebody who reads applications remembers one from this week.
NOTE_WITHIN = 7
# When it's fair to ask how far they are.
ASK_AFTER, ASK_AGAIN_AFTER = 10, 7
# As long as people remember a talk.
THANK_WITHIN = 4

# What can be written at each stage, the likely ones first.
_AT: dict[str, tuple[Purpose, ...]] = {
    "saved": ("question", "application", "other"),
    "applied": ("note", "follow_up", "question", "invitation", "withdraw", "other"),
    "interview": ("invitation", "thanks", "follow_up", "question", "withdraw", "other"),
    "offer": ("question", "withdraw", "other"),
    "closed": ("feedback", "thanks", "withdraw", "other"),
}


@dataclass(frozen=True)
class Earlier:
    """An email that's there already."""

    purpose: Purpose
    made_at: datetime
    sent_at: datetime | None


@dataclass(frozen=True)
class Offer:
    purpose: Purpose
    # "You applied 12 days ago, and nobody has answered yet." Without it, it's only possible.
    why: str | None = None
    # Who it would go to.
    to: Person | None = None


def offers(now: Situation, people: Sequence[Person], there: Sequence[Earlier]) -> list[Offer]:
    """Those with a reason come first."""
    found = [
        Offer(purpose, _why(purpose, now, people, there), _to_whom(purpose, now, people))
        for purpose in _AT[now.stage]
        # Whoever got an open application has it from the person already.
        if not (now.unasked and purpose == "note")
    ]
    return sorted(found, key=lambda each: each.why is None)


def _to_whom(purpose: Purpose, now: Situation, people: Sequence[Person]) -> Person | None:
    """An open application goes to somebody, when there's no address for it."""
    to = to_whom(purpose, people)
    return to or (to_whom("question", people) if now.unasked else None)


def to_whom(purpose: Purpose, people: Sequence[Person]) -> Person | None:
    """An application goes where the ad wants it, a word of thanks to whoever was there, and
    anything else to a person rather than to an address."""
    if purpose == "application":
        return next((each for each in people if each.takes_applications), None)
    if purpose in ("thanks", "invitation"):
        order = ("interview", "own", "ad")
        people = sorted(people, key=lambda each: order.index(each.source))
    reachable = [each for each in people if each.email]
    named = [each for each in reachable if each.name]
    if purpose in ("thanks", "invitation"):
        # Whoever they've met counts for the greeting, with or without an address.
        named = [each for each in people if each.name and each.source == "interview"] or named
    return next(iter([*named, *reachable]), None)


def _why(
    purpose: Purpose, now: Situation, people: Sequence[Person], there: Sequence[Earlier]
) -> str | None:
    """Nothing, when it has been written since what it's about."""
    since = _about(purpose, now)
    days = {(each.sent_at or each.made_at).date() for each in there if each.purpose == purpose}
    if since and any(day >= since for day in days):
        return None
    return next(_reasons(purpose, now, people, there), None)


def _about(purpose: Purpose, now: Situation) -> date | None:
    """The day of what an email is about."""
    match purpose:
        case "thanks":
            return now.behind.held_on if now.behind else now.since
        case "question" | "application" | "note" | "feedback" | "withdraw":
            return date.min
        case _:
            return None


def _reasons(
    purpose: Purpose, now: Situation, people: Sequence[Person], there: Sequence[Earlier]
) -> Iterator[str]:
    applied = (now.today - now.applied_on).days if now.applied_on else None
    sent = [(now.today - each.sent_at.date()).days for each in there if each.sent_at]
    asked = next((each for each in people if each.is_in_the_ad and each.name and each.email), None)
    match purpose:
        case "question" if now.stage == "saved" and asked:
            yield f"The ad names {asked.name} for questions."
        case "application" if now.unasked:
            yield "Nobody has advertised this, so there's no form. It goes to a person."
        case "application" if to := to_whom(purpose, people):
            yield f"The ad wants applications sent to {to.email}."
        case "note" if asked and applied is not None and applied <= NOTE_WITHIN and now.applied_on:
            yield f"You applied {on(now.applied_on, now.today)}, and the ad names {asked.name}."
        case "follow_up":
            yield from _nobody_answered(now, applied, sent)
        case "invitation" if talk := now.ahead:
            if not _answered(talk.created_at.date(), there):
                yield f"{talk.name} is {on(talk.held_on, now.today)}. Tell them that it suits you."
        case "thanks" if (talk := now.behind) and (now.today - talk.held_on).days <= THANK_WITHIN:
            yield f"{talk.name} was {on(talk.held_on, now.today)}. A short thank-you gets read."
        case "feedback" if now.outcome == "rejected" and now.since:
            yield "You can ask what decided it. Some employers tell, and it costs one email."
        case "withdraw" if now.outcome == "withdrawn":
            yield "You've closed it. Tell them, so that nobody waits for you."
        case _:
            return


def _answered(since: date, there: Collection[Earlier]) -> bool:
    return any(
        each.purpose == "invitation" and (each.sent_at or each.made_at).date() >= since
        for each in there
    )


def _nobody_answered(now: Situation, applied: int | None, sent: Sequence[int]) -> Iterator[str]:
    if sent and min(sent) < ASK_AGAIN_AFTER:
        return
    if now.stage == "applied" and applied is not None and applied >= ASK_AFTER:
        yield f"You applied {applied} days ago, and nobody has answered yet."
    elif now.stage == "interview" and now.behind and now.ahead is None:
        days = (now.today - now.behind.held_on).days
        if days >= ASK_AGAIN_AFTER:
            yield f"Your last interview was {days} days ago."
