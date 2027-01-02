"""How many jobs come up each month, and what they ask for, one month next to another.

Ads are deleted some months after they close, so the numbers of each month are kept apart from
them. A month is counted again every day until the next two have passed, because employers that
join later bring ads from before. After that its numbers stay.

Two things could look like a trend without being one. New places to read from bring more jobs, so
only employers and job sites that were there all along count towards the number of jobs. And with
few ads a handful decides, so skills are compared only when both months have enough of them and the
difference is too large for chance.
"""

import math
from collections import Counter, defaultdict
from collections.abc import Collection, Iterable, Mapping, Sequence, Set
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.db.models import IS_SITE, Company, Job, JobRequirements, MarketMonth
from landswell.jobs.cleanup import UNREAD
from landswell.matching.related import is_known, with_wholes
from landswell.reading.roles import KINDS
from landswell.reading.skills import LINES_OF_WORK, catalog

# The first boards were read in this month.
FIRST = date(2026, 12, 1)
# The months that are counted again, this one included.
STILL_MOVING = 3
COUNTED_EVERY = timedelta(hours=20)
# A board without dates has all its ads come up on the day we first read it.
_FIRST_LOOK = timedelta(days=2)

HOME = "FI"
SHOWN = 6
MOST_KINDS = 3
# Below this many ads in a month a handful of them would decide.
ENOUGH = 50
# A difference counts from so many points on, when chance makes one that large less than one time
# in a hundred.
POINTS, SIGMAS = 0.04, 2.6
MOST_SKILLS = 4


def month_of(day: date) -> date:
    return day.replace(day=1)


def months_before(month: date, count: int) -> date:
    years, months = divmod(month.year * 12 + month.month - 1 - count, 12)
    return date(years, months + 1, 1)


def kinds_of(roles: Iterable[str]) -> list[str]:
    """The groups these belong to, each once. They hold enough ads to compare, which a single role
    seldom does."""
    return list(
        dict.fromkeys(kind for role in roles for kind, (_, of) in KINDS.items() if role in of)
    )


# Counting


async def count_months(session: AsyncSession, now: datetime | None = None) -> int:
    """Count the months that can still change, at most once a day. The caller commits."""
    now = now or datetime.now(UTC)
    last = await session.scalar(select(func.max(MarketMonth.counted_at)))
    if last and last > now - COUNTED_EVERY:
        return 0
    this = month_of(now.date())
    months = [months_before(this, back) for back in range(STILL_MOVING)]
    counted = [month for month in months if month >= FIRST]
    for month in counted:
        row = insert(MarketMonth).values(
            month=month, counts=await _count(session, month), counted_at=now
        )
        await session.execute(
            row.on_conflict_do_update(
                index_elements=[MarketMonth.month],
                set_={"counts": row.excluded.counts, "counted_at": row.excluded.counted_at},
            )
        )
    return len(counted)


async def _count(session: AsyncSession, month: date) -> dict[str, Any]:
    """The ads that came up in this month:

    - `places`: for each board and kind of work, how many in Finland and how many elsewhere
    - `skills`: for each kind of work, how many ads there are and how many ask for each skill
    - `pay`: in Finland and elsewhere, how many ads name the pay, and how many there are
    """
    start = datetime(month.year, month.month, 1, tzinfo=UTC)
    after = months_before(month, -1)
    rows = await session.execute(
        select(
            Company.slug,
            Job.countries,
            JobRequirements.roles,
            JobRequirements.must_skills,
            JobRequirements.salary.is_not(None),
        )
        .join(Company, Company.id == Job.company_id)
        .join(JobRequirements, JobRequirements.job_id == Job.id)
        .where(
            Job.added_by.is_(None),
            Job.listed_at >= start,
            Job.listed_at < datetime(after.year, after.month, 1, tzinfo=UTC),
            Job.published_at.is_not(None) | (Job.listed_at > Company.created_at + _FIRST_LOOK),
        )
    )
    places: dict[str, dict[str, list[int]]] = defaultdict(lambda: defaultdict(lambda: [0, 0]))
    ads: Counter[str] = Counter()
    asked: dict[str, Counter[str]] = defaultdict(Counter)
    pay = {"finland": [0, 0], "elsewhere": [0, 0]}
    known = catalog().skills
    for slug, countries, roles, must_skills, names_pay in rows:
        abroad = HOME not in countries
        skills = {*with_wholes(skill for skill in must_skills if skill in known)} - LINES_OF_WORK
        for kind in kinds_of(roles):
            places[slug][kind][abroad] += 1
            ads[kind] += 1
            asked[kind].update(skills)
        named = pay["elsewhere" if abroad else "finland"]
        named[0] += names_pay
        named[1] += 1
    return {
        "places": places,
        "skills": {
            kind: {
                "ads": count,
                # One ad that asks for something says nothing about a month.
                "asked": {skill: n for skill, n in asked[kind].most_common() if n > 1},
            }
            for kind, count in ads.items()
        },
        "pay": pay,
    }


# Reading


@dataclass(frozen=True)
class Month:
    month: date
    finland: int
    elsewhere: int
    # It's over, so no more will come.
    complete: bool


@dataclass(frozen=True)
class SkillShare:
    """How many of a hundred ads ask for it, and how many did the month before."""

    skill: str
    known: bool
    now: int
    before: int


@dataclass(frozen=True)
class Compared:
    before: date
    now: date


@dataclass(frozen=True)
class Trend:
    """One kind of work, as the Jobs page has them."""

    kind: str
    label: str
    months: Sequence[Month]
    # The two months whose ads were compared, or None while there are too few.
    compared: Compared | None
    more: Sequence[SkillShare]
    less: Sequence[SkillShare]


@dataclass(frozen=True)
class NamedPay:
    """Of a hundred ads in Finland, how many say what the job pays."""

    month: date
    share: int


@dataclass(frozen=True)
class Trends:
    kinds: Sequence[Trend]
    # Where the numbers of jobs come from: what was there for all of these months.
    employers: int
    sites: int
    pay: Sequence[NamedPay]


@dataclass(frozen=True)
class _Counted:
    """What `_count` found for a month, for the kinds of work someone wants."""

    month: date
    places: Mapping[str, Mapping[str, tuple[int, int]]]
    pay: tuple[int, int]
    skills: Mapping[str, Mapping[str, Any] | None]


async def read_trends(
    session: AsyncSession,
    wanted: Sequence[str],
    skills: Set[str],
    now: datetime | None = None,
) -> Trends | None:
    """For the kinds of work someone wants. None when we don't know any, or nothing has been
    counted yet."""
    now = now or datetime.now(UTC)
    this = month_of(now.date())
    kinds = kinds_of(wanted)[:MOST_KINDS]
    if not kinds:
        return None
    counts = MarketMonth.counts
    rows = await session.execute(
        select(
            MarketMonth.month,
            counts["places"],
            counts["pay"]["finland"],
            *(counts["skills"][kind] for kind in kinds),
        )
        .where(MarketMonth.month > months_before(this, SHOWN), MarketMonth.month <= this)
        .order_by(MarketMonth.month)
    )
    months = [
        _Counted(month, places, pay, dict(zip(kinds, skills, strict=True)))
        for month, places, pay, *skills in map(tuple[Any, ...], rows)
    ]
    if not months:
        return None
    # A board that joins within a month of the first still brings most of what it had then.
    joined = months_before(months[0].month, -2)
    boards = {
        slug: bool(site)
        for slug, site in await session.execute(
            select(Company.slug, IS_SITE).where(
                Company.created_at < datetime(joined.year, joined.month, 1, tzinfo=UTC),
                Company.last_success_at > now - UNREAD,
            )
        )
    }
    if not boards:
        return None
    return Trends(
        kinds=[_trend(kind, months, boards, skills, this) for kind in kinds],
        employers=sum(not site for site in boards.values()),
        sites=sum(boards.values()),
        pay=[
            NamedPay(each.month, round(100 * each.pay[0] / each.pay[1]))
            for each in months
            if each.pay[1] >= ENOUGH
        ][-2:],
    )


def _trend(
    kind: str,
    months: Sequence[_Counted],
    boards: Collection[str],
    skills: Set[str],
    this: date,
) -> Trend:
    shown: list[Month] = []
    for each in months:
        at = [each.places.get(slug, {}).get(kind, (0, 0)) for slug in boards]
        finland, elsewhere = sum(here for here, _ in at), sum(there for _, there in at)
        shown.append(Month(each.month, finland, elsewhere, each.month < this))
    full = [
        (each.month, found)
        for each in months
        if (found := each.skills[kind]) and found["ads"] >= ENOUGH
    ]
    if len(full) < 2:
        return Trend(kind, KINDS[kind][0], shown, None, (), ())
    (earlier, before), (later, now) = full[-2:]
    moved = list(_moved(before, now))
    names = catalog().skills

    def most(found: Iterable[tuple[float, str, float, float]]) -> list[SkillShare]:
        return [
            SkillShare(
                names[slug].name,
                is_known(slug, skills),
                round(100 * share),
                round(100 * was),
            )
            for _, slug, was, share in list(found)[:MOST_SKILLS]
        ]

    return Trend(
        kind,
        KINDS[kind][0],
        shown,
        Compared(earlier, later),
        most(sorted((each for each in moved if each[0] > 0), reverse=True)),
        most(sorted(each for each in moved if each[0] < 0)),
    )


def _moved(
    before: Mapping[str, Any], now: Mapping[str, Any]
) -> Iterable[tuple[float, str, float, float]]:
    """The skills whose share of the ads has changed for real: by how much, which one, from what
    and to what."""
    then, later = before["ads"], now["ads"]
    for slug in before["asked"].keys() | now["asked"].keys():
        if slug not in catalog().skills:
            continue  # It has another name by now.
        old, new = before["asked"].get(slug, 0), now["asked"].get(slug, 0)
        was, share = old / then, new / later
        both = (old + new) / (then + later)
        chance = math.sqrt(both * (1 - both) * (1 / then + 1 / later))
        if abs(share - was) >= max(POINTS, SIGMAS * chance):
            yield share - was, slug, was, share
