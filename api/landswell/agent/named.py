"""Which job someone means, and whether they want another letter for it.

Models take a shortcut now and then. They guess the number of a job before they've looked for it, or
they read out the letter that's there when someone has asked for a warmer one. What the person
wrote settles both.
"""

import re

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.agent.desk import Desk
from landswell.agent.jobs import read_jobs
from landswell.db.models import Application, Job
from landswell.employers.names import key_for, with_dashes
from landswell.jobs.search import JobRow
from landswell.voice.tones import ToneName

_LETTER = r"(?:\W+\w+){0,2}\W+letter\b"
_ANOTHER = re.compile(
    rf"\b(?:another|(?:a|one) new|different|fresh|second){_LETTER}"
    r"|\b(?:again|rewrite|re-write|redo|start over)\b"
    r"|\b(?:warmer|friendlier|shorter|longer|plainer|simpler|livelier|calmer|bolder)\b"
    r"|\b(?:more|less|too)\W+(?:warm|friendly|formal|confident|lively|plain|simple|personal|stiff"
    r"|long|short)\b",
    re.IGNORECASE,
)
_WORDS: dict[ToneName, str] = {
    "plain": "plain|simpl",
    "warm": "warm|friendl",
    "confident": "confident|bold",
    "formal": "formal",
    "lively": "livel",
}
_TONES = {
    tone: re.compile(rf"(?<!less )(?<!not )(?<!too )\b(?:{words})", re.IGNORECASE)
    for tone, words in _WORDS.items()
}


def wants_another(desk: Desk) -> bool:
    """Whether the letter that's there isn't what they asked for."""
    return bool(desk.they_wrote and _ANOTHER.search(desk.they_wrote[0]))


def tone_named(desk: Desk) -> ToneName | None:
    """The tone that they asked for. None when it's more than one of ours, or none."""
    asked = desk.they_wrote[0] if desk.they_wrote else ""
    named: list[ToneName] = [name for name in _WORDS if _TONES[name].search(asked)]
    return named[0] if len(named) == 1 else None


async def find_job(session: AsyncSession, desk: Desk, job_id: int) -> JobRow | None:
    """The job with this number. When no tool has told the agent of it, it's a guess, and then the
    one job on their board counts whose employer they named."""
    if job_id not in desk.seen and (named := await _on_board(session, desk)):
        job_id = named
    rows = await read_jobs(session, desk.viewer, [job_id])
    desk.saw(rows)
    return rows[0] if rows else None


async def _on_board(session: AsyncSession, desk: Desk) -> int | None:
    if not desk.they_wrote:
        return None
    there = await session.execute(
        select(Job.id, Job.company_name)
        .join(Application, Application.job_id == Job.id)
        .where(Application.user_id == desk.user_id)
    )
    names = [(job_id, f"-{key_for(company)}-") for job_id, company in there]
    for text in desk.they_wrote:
        said = f"-{with_dashes(text)}-"
        if found := [job_id for job_id, name in names if name in said]:
            desk.saw(await read_jobs(session, desk.viewer, found))
            # Two jobs at one employer differ by their title.
            meant = desk.meant(text, found) if len(found) > 1 else found
            return meant[0] if len(meant) == 1 else None
    return None
