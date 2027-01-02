"""What the open jobs in Finland ask for, for anyone who looks: the public page about skills.

A few ads or one large employer could make anything look common. So a kind of work is shown only
with enough ads from enough employers, and a skill only when several employers ask for it.
"""

from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from statistics import median

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.db.models import Job, JobRequirements
from landswell.insights.months import HOME, kinds_of
from landswell.jobs.search import FINNISH_VERDICTS, FinnishChoice
from landswell.matching.related import with_wholes
from landswell.reading.roles import KINDS
from landswell.reading.skills import LINES_OF_WORK, catalog

# Sales and accounts are somebody else's page.
LEFT_OUT = frozenset({"business"})
ENOUGH_JOBS, ENOUGH_EMPLOYERS = 15, 5
# So many employers have to ask for a skill.
SEVERAL = 3
SKILLS = 12
# So many ads have to name the pay, and so many employers. The same number of ads goes for years.
ENOUGH_ADS, ENOUGH_PAYING = 10, 4
# What a year of pay and a month of it come to in a month.
_A_MONTH = {"month": 1.0, "year": 1 / 12}


@dataclass(frozen=True)
class Opening:
    employer: str
    kinds: Sequence[str]
    skills: frozenset[str]
    finnish: str
    years: int | None
    # The lowest and the highest pay in euros a month.
    pay: tuple[float, float] | None


@dataclass(frozen=True)
class Wanted:
    slug: str
    name: str
    jobs: int


@dataclass(frozen=True)
class Pay:
    """The middle of what the ads name as their lowest and as their highest."""

    low: int
    high: int
    jobs: int


@dataclass(frozen=True)
class Asked:
    """What one kind of work asks for, or all of them together."""

    key: str
    name: str
    jobs: int
    employers: int
    skills: list[Wanted]
    finnish: dict[FinnishChoice, int]
    # The middle of the years that ads ask for, and how many of them name any.
    years: int | None
    with_years: int
    pay: Pay | None


@dataclass(frozen=True)
class Market:
    all: Asked
    kinds: list[Asked]


async def what_jobs_ask_for(session: AsyncSession) -> Market:
    openings = [opening for opening in await _openings(session) if opening.kinds]
    each = [
        _asked(key, name, [opening for opening in openings if key in opening.kinds])
        for key, (name, _) in KINDS.items()
        if key not in LEFT_OUT
    ]
    kinds = [
        kind for kind in each if kind.jobs >= ENOUGH_JOBS and kind.employers >= ENOUGH_EMPLOYERS
    ]
    kinds.sort(key=lambda kind: -kind.jobs)
    return Market(_asked("all", "All tech jobs", openings), kinds)


async def _openings(session: AsyncSession) -> list[Opening]:
    """The open tech jobs in Finland. What people have added themselves is theirs alone."""
    rows = await session.execute(
        select(
            Job.company_name,
            JobRequirements.roles,
            JobRequirements.must_skills,
            JobRequirements.finnish,
            JobRequirements.years,
            JobRequirements.salary,
        )
        .join(JobRequirements, JobRequirements.job_id == Job.id)
        .where(Job.closed_at.is_(None), Job.added_by.is_(None), Job.countries.op("&&")([HOME]))
    )
    known = catalog().skills
    return [
        Opening(
            employer=employer,
            kinds=[kind for kind in kinds_of(roles) if kind not in LEFT_OUT],
            skills=frozenset(with_wholes(skill for skill in must if skill in known))
            - LINES_OF_WORK,
            finnish=finnish,
            years=years,
            pay=_a_month(salary),
        )
        for employer, roles, must, finnish, years, salary in rows
    ]


def _a_month(salary: dict[str, object] | None) -> tuple[float, float] | None:
    """Nothing for pay by the hour or in another currency, which would take a guess."""
    if not salary or salary["currency"] != "EUR":
        return None
    share = _A_MONTH.get(str(salary["per"]))
    low, high = salary["low"] or salary["high"], salary["high"] or salary["low"]
    if share is None or not isinstance(low, int | float) or not isinstance(high, int | float):
        return None
    return low * share, high * share


def _asked(key: str, name: str, openings: Sequence[Opening]) -> Asked:
    verdicts = Counter(opening.finnish for opening in openings)
    years = [opening.years for opening in openings if opening.years is not None]
    return Asked(
        key=key,
        name=name,
        jobs=len(openings),
        employers=_employers(openings),
        skills=_wanted(openings),
        finnish={
            choice: sum(verdicts[verdict] for verdict in of)
            for choice, of in FINNISH_VERDICTS.items()
        },
        years=round(median(years)) if len(years) >= ENOUGH_ADS else None,
        with_years=len(years),
        pay=_pay(openings),
    )


def _employers(openings: Iterable[Opening]) -> int:
    return len({opening.employer.casefold() for opening in openings})


def _wanted(openings: Sequence[Opening]) -> list[Wanted]:
    asked = Counter(skill for opening in openings for skill in opening.skills)
    known = catalog().skills
    found: list[Wanted] = []
    for skill, jobs in sorted(asked.items(), key=lambda each: (-each[1], known[each[0]].name)):
        if len(found) == SKILLS:
            break
        if _employers(opening for opening in openings if skill in opening.skills) >= SEVERAL:
            found.append(Wanted(skill, known[skill].name, jobs))
    return found


def _pay(openings: Sequence[Opening]) -> Pay | None:
    employers = _employers(opening for opening in openings if opening.pay)
    paying = [opening.pay for opening in openings if opening.pay]
    if len(paying) < ENOUGH_ADS or employers < ENOUGH_PAYING:
        return None
    return Pay(
        low=_middle(low for low, _ in paying),
        high=_middle(high for _, high in paying),
        jobs=len(paying),
    )


def _middle(amounts: Iterable[float]) -> int:
    """To a hundred: more would look more exact than it is."""
    return round(median(amounts) / 100) * 100
