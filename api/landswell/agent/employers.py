"""What the agent hears about an employer: the notes there are, or new ones."""

import re
import time

from landswell.agent.deadline import ROOM_TO_ANSWER
from landswell.agent.desk import Desk
from landswell.agent.jobs import read_jobs
from landswell.agent.papers import NO_SUCH_JOB
from landswell.agent.steps import Step
from landswell.core.outside import Outside
from landswell.db.usage import LimitReached
from landswell.employers import service
from landswell.employers.names import shown_host
from landswell.employers.register import TROUBLES, Registered
from landswell.employers.store import Known, is_fresh, read_known
from landswell.llm.fair import PartUsed

KIND = "about_employer"
# So that there's time for the rest of the run.
SECONDS, PAGES, LEAST_SECONDS = 50.0, 3, 20.0
MOST_LINES = 14
_ASKS = re.compile(
    r"\bcompan(?:y|ies)\b|\bemployers?\b|\bfirms?\b|\bstart-?ups?\b|\bculture\b|\bcustomers?\b|"
    r"\bknow about\b|\btell me (?:more )?about\b|\bread up\b|\bresearch\b|\bfind out\b|"
    r"\bwhat (?:do|does|is|are) (?!my|the best|you\b)[^?.]{2,60}\b(?:do|make|build|like|known)\b|"
    r"\byrity\w+|\btyönantaj\w+|\bföretag\w*|\barbetsgivare\w*|\bunternehmen\w*",
    re.IGNORECASE,
)


def about_employers(desk: Desk) -> bool:
    """Whether there's any talk of who they'd work for."""
    return any(map(_ASKS.search, desk.they_wrote))


async def about_employer(desk: Desk, why: str, job_id: int) -> str:
    """Their notes, after a look around when nobody has read up on them yet."""
    async with desk.sessions() as session:
        rows = await read_jobs(session, desk.viewer, [job_id])
        desk.saw(rows)
        if not rows:
            return NO_SUCH_JOB
        name = rows[0].job.company_name
        known = await read_known(session, desk.user_id, name)
    async with desk.steps.working(KIND, f"Looking up {name}", f"Looked up {name}", why) as step:
        step.jobs = [job_id]
        why_not = None if is_fresh(known.employer) else await _read_up(desk, name)
        async with desk.sessions() as session:
            known = await read_known(session, desk.user_id, name)
        lines = _lines(known)
        if not lines:
            step.status, step.found = "failed", why_not or "Nobody has written about them."
            return f"Nothing is known about {name} besides the ad. {step.found}"
        step.found = _found(known, step)
        # What an answer says about this job may come from here as well.
        desk.employers[job_id] = [line.text for line in known.backing]
        said = [f"{name}, besides the ad:", *lines]
        if why_not:
            said.append(f"Couldn't look for more: {why_not}")
        return desk.tells("\n".join(said))


async def _read_up(desk: Desk, name: str) -> str | None:
    """Returns why it couldn't, in words for the person."""
    seconds = min(SECONDS, desk.deadline.at_most - ROOM_TO_ANSWER)
    if seconds < LEAST_SECONDS:
        return "There was no time left for it."
    began = time.monotonic()
    try:
        async with desk.sessions() as session:
            hints = await service.begin(session, desk.user_id, name)
        async with (
            Outside() as outside,
            service.read_up(
                desk.sessions, desk.settings, desk.user_id, hints, outside,
                pages=PAGES, seconds=seconds,
            ) as live,
        ):  # fmt: skip
            async for _ in live.changes():
                pass
    except service.AlreadyReading:
        return "Someone is reading up on them right now."
    except service.MadeUp:
        return "They only exist in the demo."
    except PartUsed as exc:
        return exc.in_short
    except LimitReached:
        return "You've had today's share of these. There are new ones tomorrow."
    desk.deadline.leave_out(time.monotonic() - began)
    async with desk.sessions() as session:
        known = await read_known(session, desk.user_id, name)
    return known.employer.problem if known.employer else None


def _lines(known: Known) -> list[str]:
    """The person's own words first. Each line says where it's from."""
    lines = [f"- {line.text} ({line.where})" for line in known.lines][:MOST_LINES]
    if (row := known.employer) and row.registered:
        company = Registered(**row.registered)
        lines += [f"- {line} (From the business register)" for line in company.lines]
        if company.trouble:
            lines.append(f"- {TROUBLES[company.trouble]} Tell them so.")
    return lines


def _found(known: Known, step: Step) -> str:
    notes = len(known.lines)
    places = dict.fromkeys(
        "Wikipedia" if each.source.kind == "wikipedia" else shown_host(each.source.url or "")
        for each in known.notes
        if each.source.url and each.source.kind != "register"
    )
    where = f" from {', '.join(list(places)[:3])}" if places else ""
    return f"{notes} note{'' if notes == 1 else 's'}{where}"
