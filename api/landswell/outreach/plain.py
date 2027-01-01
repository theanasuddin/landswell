"""The plain version of each email. Rules write it, so it's there at once and has nothing in it
that isn't so. A model can make more of some of them afterwards."""

import re
from collections.abc import Collection
from dataclasses import dataclass

from landswell.db.models import Interview
from landswell.letters.text import sentences_of
from landswell.outreach.purposes import Purpose
from landswell.outreach.situation import Situation, on, written
from landswell.voice.voice import Voice

MOST_LINKS = 2
# Where a first name on its own would be too close.
_BY_FULL_NAME = frozenset({"AT", "CH", "DE"})


@dataclass(frozen=True)
class Recipient:
    """Who an email goes to. It can also be an address that belongs to nobody in particular."""

    name: str | None = None
    role: str | None = None
    email: str | None = None
    phone: str | None = None


def subject_of(purpose: Purpose, now: Situation) -> str:
    talk = now.ahead or now.behind
    if now.unasked:
        return _subject_unasked(purpose, now)
    subjects: dict[Purpose, str] = {
        "question": f"A question about the {now.title} job",
        "application": ", ".join(filter(None, [f"Application for {now.title}", now.name])),
        "note": f"My application for {now.title}",
        "follow_up": f"My application for {now.title}",
        "invitation": f"Interview for {now.title}"
        + (f", {written(talk.held_on, now.today)}" if talk and talk is now.ahead else ""),
        "thanks": f"Thank you for the interview ({now.title})",
        "feedback": f"My application for {now.title}",
        "withdraw": f"Withdrawing my application for {now.title}",
        "other": f"The {now.title} job",
    }
    return subjects[purpose]


def _subject_unasked(purpose: Purpose, now: Situation) -> str:
    mine = f"My open application ({now.title})"
    subjects: dict[Purpose, str] = {
        "question": f"A question about working at {now.company}",
        "application": ", ".join(filter(None, [f"Open application: {now.title}", now.name])),
        "invitation": f"Our talk{f' on {_day(now.ahead, now)}' if now.ahead else ''}",
        "thanks": "Thank you for your time",
        "withdraw": f"Withdrawing my open application ({now.title})",
    }
    return subjects.get(purpose, mine)


def _day(talk: Interview, now: Situation) -> str:
    return written(talk.held_on, now.today)


def hello(to: Recipient | None, now: Situation, voice: Voice) -> str:
    if to is None or not to.name:
        return voice.hello(now.company)
    formal = voice.greets_with == "Dear" or not _BY_FULL_NAME.isdisjoint(now.countries)
    return f"{voice.greets_with} {to.name if formal else to.name.split()[0]},"


def bye(now: Situation, voice: Voice) -> str:
    """The goodbye, the name, and where to reach them."""
    links = [_short(link) for link in now.links[:MOST_LINKS]]
    return "\n".join(filter(None, [voice.bye(now.name), now.phone, *links]))


def _short(link: str) -> str:
    return re.sub(r"^https?://(?:www\.)?", "", link.strip()).rstrip("/")


def plain(
    purpose: Purpose,
    now: Situation,
    voice: Voice,
    said: str | None = None,
    *,
    agrees: bool = True,
    attached: Collection[str] = (),
) -> tuple[list[str], list[str]]:
    """The paragraphs between the greeting and the goodbye, and the sentences that are ours.
    `said` is what the person wants to ask or tell, and stays the way they typed it. `agrees` is
    for an invitation, and says whether the time suits them."""
    theirs = [line.strip() for line in (said or "").splitlines() if line.strip()]
    match purpose:
        case "question":
            several = sum(line.count("?") for line in theirs) > 1
            first = f"I'd like to apply for the {now.title} job"
            if now.unasked:
                first = f"I'd like to work at {now.company}"
            if now.stage != "saved":
                first = _applied(now)
            unclear = "a few things aren't" if several else "one thing isn't"
            paragraphs = [
                f"{first}, and {unclear} clear to me yet.",
                *theirs,
                "A short answer is enough.",
            ]
        case "application":
            first = f"I'd like to apply for the {now.title} job at {now.company}."
            last = f"If anything is missing, write to me{' or call me' if now.phone else ''}."
            if now.unasked:
                first = (
                    f"I'd like to work at {now.company}, and this is an open application "
                    f"({now.title})."
                )
                last = "Could we talk for a quarter of an hour?"
            paragraphs = [f"{first} {_attached(attached)}", *theirs, last]
        case "note":
            paragraphs = [
                f"{_applied(now)}, and since the ad names you, I'm writing to you as well.",
                *theirs,
                "If you'd like to know more about something in my application, I'm happy to tell "
                "you.",
            ]
        case "follow_up":
            paragraphs = [
                f"{_applied(now)} and would like to ask how far you are with it. I'm still "
                "interested.",
                *(theirs or ["If there's anything else you need from me, I'll send it."]),
            ]
        case "invitation":
            paragraphs = [f"Thank you for the invitation. {_about_the_time(now, agrees, theirs)}"]
            paragraphs += theirs if agrees else []
        case "thanks":
            when = on(now.behind.held_on, now.today) if now.behind else ""
            about = re.sub(r"[.\s]+$", "", " ".join(theirs))
            paragraphs = [
                f"Thank you for your time{f' {when}' if when else ''}."
                + (f" I enjoyed talking about {about}." if about else "")
                + " I have a better picture of the work now, and I'd like to do it.",
                "If there's anything else you'd like to know, just ask.",
            ]
        case "feedback":
            liked = "work with you" if now.unasked else "do it"
            paragraphs = [
                f"Thank you for letting me know about {_the_job(now)}. I'd have liked to {liked}, "
                "so I'd be glad to hear what decided it, and what I could do better next time. "
                "One sentence is enough.",
                *theirs,
            ]
        case "withdraw":
            thanks = (
                "Thank you for the time you took to talk with me"
                if now.behind or now.stage == "interview"
                else "Thank you for your time"
            )
            paragraphs = [
                f"I'd like to take back {_the_job(now)}."
                if now.unasked
                else f"I'd like to take back my application for the {now.title} job at "
                f"{now.company}.",
                *theirs,
                f"{thanks}, and I hope you find the right person soon.",
            ]
        case "other":
            paragraphs = theirs
    spoken = [line if line in theirs else _said(line, voice) for line in paragraphs]
    ours = [each for line in spoken if line not in theirs for each in sentences_of(line)]
    return spoken, ours


def _said(line: str, voice: Voice) -> str:
    return " ".join(voice.said(sentence) for sentence in sentences_of(line))


def _the_job(now: Situation) -> str:
    return f"my open application ({now.title})" if now.unasked else f"the {now.title} job"


def _applied(now: Situation) -> str:
    when = f" {on(now.applied_on, now.today)}" if now.applied_on else ""
    if now.unasked:
        return f"I sent you an open application ({now.title}){when}"
    return f"I applied for the {now.title} job{when}"


def _attached(names: Collection[str]) -> str:
    """ "My CV and letter are attached." """
    first = [name for name in ("CV", "letter") if name in names] or ["CV"]
    others = len([name for name in names if name not in ("CV", "letter")])
    if others:
        first.append("one other document" if others == 1 else f"{others} other documents")
    *before, last = first
    listed = f"{', '.join(before)} and {last}" if before else last
    return f"My {listed} {'are' if len(first) > 1 or others > 1 else 'is'} attached."


def _about_the_time(now: Situation, agrees: bool, theirs: list[str]) -> str:
    talk = now.ahead
    when = _when(talk, now) if talk else "the time you suggest"
    if agrees:
        suits = f"{when[0].upper()}{when[1:]} works for me"
        if talk is None or talk.kind is None:
            return f"{suits}."
        if talk.kind == "video":
            return f"{suits}, and I'll join through the link you sent."
        if talk.kind == "phone":
            return f"{suits}. " + (
                f"You can reach me on {now.phone}." if now.phone else "I'll wait for your call."
            )
        if talk.kind == "on_site":
            return f"{suits}, and I'll come to your office."
        return f"I'll send it to you by {when}."
    begins = f"I'd like to talk with you, but {when} doesn't work for me."
    if not theirs:
        return f"{begins} Could we find another one?"
    times = re.sub(r"[.\s]+$", "", " or ".join(theirs))
    return f"{begins} I could make it {times}. Would that suit you?"


def _when(talk: Interview, now: Situation) -> str:
    """ "Tuesday 5 January at 14:00" """
    at = f" at {talk.starts_at:%H:%M}" if talk.starts_at else ""
    return f"{talk.held_on:%A} {written(talk.held_on, now.today)}{at}"
