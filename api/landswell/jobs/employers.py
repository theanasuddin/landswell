"""Employers that people add: finding the job board behind a name or an address, and reading it
from then on. A job someone adds by its link brings the rest of its board along too."""

import asyncio
import hashlib
import re
from collections import Counter
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import get_args
from urllib.parse import urlsplit

import httpx
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.db.models import IS_SITE, Company, Job, JobPosting
from landswell.jobs.boards import for_europe, listed_on, with_ads
from landswell.jobs.ingest import ingest_board
from landswell.jobs.refresh import board_of, known_before
from landswell.jobs.watchlist import teamtailor_hosts
from landswell.reading.roles import is_tech
from landswell.sources.base import Ats, Board, NormalizedJob, Region, SourceError
from landswell.sources.text import fold, html_to_text, is_open_application
from landswell.sources.urls import JobLink, job_key, parse_board_url

# With everything we work out about it, a job takes some 50 KB, and the free database has room
# for 500 MB.
ROOM = 5_000
# So that one employer can't take it all.
MOST_JOBS = 300
# How long a board has to answer while we're only guessing that it's there.
PATIENCE = 8.0
# Boards at most in an answer. More than one have the same name now and then.
MOST_FOUND = 5

_LEGAL_FORMS = {
    *("oy", "oyj", "ab", "abp", "as", "asa", "aps", "gmbh", "ag", "se", "bv", "nv"),
    *("ltd", "limited", "inc", "llc", "plc", "corp", "sa", "srl", "spa"),
}
# Greenhouse and Lever have two sites each. For Workable see `_on_workable`.
_SITES: list[tuple[Ats, Region]] = [
    (ats, region)
    for ats in get_args(Ats)
    for region in get_args(Region)
    if ats != "workable" and (region == "us" or ats in ("greenhouse", "lever"))
]
# It answers for any name, with an empty list when there's no such employer.
_SAY_NOTHING: frozenset[Ats] = frozenset({"smartrecruiters"})


class CannotAdd(Exception):
    """Why we can't take something in, in words for people."""

    def __init__(self, code: str, message: str, *, status: int = 422) -> None:
        super().__init__(message)
        self.code = code
        self.status = status


@dataclass(frozen=True)
class FoundBoard:
    board: Board
    name: str
    # Those that are open to people in Europe.
    jobs: list[NormalizedJob]
    # It has more than we have room for, and these are the ones in software, data and AI.
    tech_only: bool = False


@dataclass(frozen=True)
class Lookup:
    # Employers whose boards we read already.
    known: list[Company]
    found: list[FoundBoard]


async def look_up(session: AsyncSession, client: httpx.AsyncClient, what: str) -> Lookup:
    """Find an employer by its name, the address of its job board, or that of its own site."""
    address = _address_in(what)
    if address and (board := parse_board_url(address, teamtailor_hosts())):
        if company := await company_with(session, board):
            return Lookup([company], [])
        boards = [_found(board, await _listed(client, board))]
    else:
        guesses = _guesses_from_address(address) if address else _guesses_from_name(what)
        if known := await _companies_called(session, guesses[0] if address else what):
            return Lookup(known, [])
        # The rest is less likely, so it's only asked for when those aren't there.
        boards = await _with_names(client, guesses[:2]) or await _with_names(client, guesses[2:])
        if not any(each.jobs for each in boards):
            boards += await _on_workable(client, guesses, hyphenated="-" in what)
    known: list[Company] = []
    found: list[FoundBoard] = []
    for each in boards:
        company = await company_with(session, each.board, each.jobs)
        if company is None:
            found.append(each)
        elif company not in known:
            known.append(company)
    found.sort(key=lambda each: len(each.jobs), reverse=True)
    # Some employers have moved, and their old board is still there without jobs.
    return Lookup(known, [each for each in found if each.jobs][:MOST_FOUND] or found[:1])


async def add_employer(session: AsyncSession, client: httpx.AsyncClient, board: Board) -> Company:
    """Store the employer and the jobs on its board. The caller commits."""
    listed = await _listed(client, board)
    company = await company_with(session, board, listed)
    if company is None:
        company = await _store(session, board, listed)
    await _bring_in(session, client, company, listed)
    return company


async def import_job_link(session: AsyncSession, client: httpx.AsyncClient, link: JobLink) -> int:
    """Store the job behind a link to a board, plus the rest of the board. Returns the job ID.
    The caller commits."""
    company = await company_with(session, link.board)
    board = board_of(company) if company else link.board
    gone = CannotAdd(
        "job_gone",
        "That job isn't on the employer's board any more. It may have been filled.",
        status=404,
    )
    listed = await _listed(client, board)
    wanted = next((job for job in listed if job_key(job) == link.key), None)
    if wanted is None:
        raise gone
    if company is None:
        company = await _store(session, board, listed)
    await _bring_in(session, client, company, listed, wanted=link.key)
    job_id = await session.scalar(
        select(JobPosting.job_id).where(
            JobPosting.source == wanted.source, JobPosting.external_id == wanted.external_id
        )
    )
    if job_id is None:
        # Still on the list, and its ad has been taken down.
        raise gone
    return job_id


async def _bring_in(
    session: AsyncSession,
    client: httpx.AsyncClient,
    company: Company,
    listed: list[NormalizedJob],
    *,
    wanted: str | None = None,
) -> None:
    before = await known_before(session, company)
    with _in_plain_words():
        jobs = await with_ads(client, board_of(company), listed, before, wanted=wanted)
    asked_for = frozenset({wanted} if wanted else ())
    await ingest_board(session, company, jobs, keep_keys=asked_for, keep_ids=before.kept)


async def _listed(client: httpx.AsyncClient, board: Board) -> list[NormalizedJob]:
    with _in_plain_words():
        jobs = await listed_on(client, board)
    if not jobs and board.ats in _SAY_NOTHING:
        raise CannotAdd(
            "unsupported_link",
            f"{board.system} has no open jobs from '{board.token}' at the moment.",
        )
    return jobs


@contextmanager
def _in_plain_words() -> Iterator[None]:
    """A board that doesn't answer, said to the person who asks for it."""
    try:
        yield
    except SourceError as exc:
        if exc.retryable:
            said = f"{exc} Try again in a few minutes."
            raise CannotAdd("board_unavailable", said, status=502) from exc
        raise CannotAdd("unsupported_link", str(exc)) from exc


async def _store(session: AsyncSession, board: Board, jobs: list[NormalizedJob]) -> Company:
    ours, tech_only = _with_room(_for_europe(jobs))
    many, those = len(ours), " in software, data and AI" if tech_only else ""
    if many > MOST_JOBS:
        raise CannotAdd(
            "too_many_jobs",
            f"This employer has {many} open jobs{those} in Europe, and Landswell has no room for "
            "that many. You can still add single jobs that you like.",
            status=409,
        )
    open_jobs = select(func.count()).select_from(Job).where(Job.closed_at.is_(None))
    if (await session.scalar(open_jobs) or 0) + many > ROOM:
        raise CannotAdd(
            "no_room",
            "Landswell is full at the moment, so it can't read another job board. You can still "
            "add single jobs.",
            status=409,
        )
    # Two people can add the same new board at once. The second insert does nothing.
    await session.execute(
        insert(Company)
        .values(
            slug=_slug_for(board),
            name=name_of(board, jobs),
            ats=board.ats,
            board_token=board.token,
            region=board.region,
            on_watchlist=False,
            tech_only=tech_only,
            next_fetch_at=datetime.now(UTC) + timedelta(hours=4),
        )
        .on_conflict_do_nothing()
    )
    company = await company_with(session, board)
    if company is None:  # pragma: no cover - the insert or a concurrent one made it
        raise CannotAdd("import_failed", "We couldn't store that. Try again.", status=500)
    return company


# What we know already


async def company_with(
    session: AsyncSession, board: Board, jobs: Iterable[NormalizedJob] = ()
) -> Company | None:
    """The employer with this board. Its jobs tell too, because one board can have two
    addresses."""
    company = await session.scalar(
        select(Company).where(
            Company.ats == board.ats, func.lower(Company.board_token) == board.token.lower()
        )
    )
    if company is not None:
        return company
    ids = [job.external_id for job in jobs]
    return await session.scalar(
        select(Company)
        .join(JobPosting, JobPosting.company_id == Company.id)
        .where(JobPosting.source == board.ats, JobPosting.external_id.in_(ids))
        .limit(1)
    )


async def _companies_called(session: AsyncSession, name: str) -> list[Company]:
    """Also those whose name goes on after it, such as Siili Solutions for Siili."""
    wanted = " ".join(_without_legal_form(name))
    companies = await session.scalars(
        select(Company).where(~IS_SITE).order_by(func.lower(Company.name))
    )
    return [each for each in companies if f"{fold(each.name)} ".startswith(f"{wanted} ")]


# Guessing where a board is


def _address_in(what: str) -> str | None:
    """The web address someone typed, with or without https:// in front."""
    if "://" in what:
        return what
    return f"https://{what}" if re.fullmatch(r"[\w-]++(?:\.[\w-]++)++(?:[/?#]\S*)?", what) else None


# What stands between the employer's own name and the country in some addresses.
_BEFORE_COUNTRY = {"co", "com", "org", "net", "ac"}
# Sites with the ads of many employers, whose own name isn't what someone is after.
_MANY_EMPLOYERS = {
    *("linkedin", "indeed", "glassdoor", "monster", "stepstone", "xing", "wellfound", "google"),
    *("duunitori", "jobly", "oikotie", "tyomarkkinatori", "kuntarekry", "thehub", "jobbsafari"),
    *("arbetsformedlingen", "platsbanken", "himalayas", "valtiolle"),
    *("greenhouse", "lever", "ashbyhq", "recruitee", "teamtailor", "myworkdayjobs", "workable"),
    *("smartrecruiters", "personio", "jobylon"),
}


def _guesses_from_address(address: str) -> list[str]:
    """`careers.example.com` is Example's, and a board may be called "examplecom" as well."""
    try:
        host = (urlsplit(address).hostname or "").lower()
    except ValueError:
        host = ""
    *labels, ending = host.split(".")
    if len(labels) > 1 and labels[-1] in _BEFORE_COUNTRY:
        labels.pop()
    name = labels[-1] if labels else ending
    if name in _MANY_EMPLOYERS:
        raise CannotAdd(
            "not_an_employer",
            "That site has the jobs of many employers. Type the name of the one you mean.",
        )
    return _likely(name, f"{name}{ending}", name.replace("-", ""), f"{name}oy")


def _guesses_from_name(name: str) -> list[str]:
    """What an employer may be called in the address of its board, the likeliest first."""
    words = _without_legal_form(name)
    own = [word for word in words if word != "the"] or [""]
    joined = "".join(words)
    whole = "".join(fold(name).split())
    return _likely(joined, own[0], whole, "-".join(words), f"{joined}oy")


def _without_legal_form(name: str) -> list[str]:
    words = fold(name).split()
    while len(words) > 1 and words[-1] in _LEGAL_FORMS:
        words.pop()
    return words


def _likely(first: str, *others: str) -> list[str]:
    """Those that can stand in an address, each of them once."""
    fits = re.compile(r"[a-z0-9][a-z0-9-]*[a-z0-9]")
    if not fits.fullmatch(first):
        said = "Type the employer's name, or the address of its careers page."
        raise CannotAdd("not_an_employer", said)
    return list(dict.fromkeys([first, *filter(fits.fullmatch, others)]))


async def _with_names(client: httpx.AsyncClient, names: Iterable[str]) -> list[FoundBoard]:
    boards = [Board(ats, name, region) for name in names for ats, region in _SITES]
    found = await asyncio.gather(*(_there(client, board) for board in boards))
    return [each for each in found if each]


async def _there(client: httpx.AsyncClient, board: Board) -> FoundBoard | None:
    try:
        async with asyncio.timeout(PATIENCE):
            jobs = await listed_on(client, board)
    except (SourceError, TimeoutError):
        return None
    return _found(board, jobs) if jobs or board.ats not in _SAY_NOTHING else None


async def _on_workable(
    client: httpx.AsyncClient, guesses: list[str], *, hyphenated: bool
) -> list[FoundBoard]:
    """Workable turns away programs that ask for boards that aren't there, for an hour or longer,
    and then nobody's board can be read. So it's asked last, and for one name only."""
    with_hyphen = (name for name in guesses if "-" in name)
    name = next(with_hyphen, guesses[0]) if hyphenated else guesses[0]
    board = await _there(client, Board("workable", name))
    return [board] if board else []


# What a board says


def _found(board: Board, jobs: list[NormalizedJob]) -> FoundBoard:
    ours, tech_only = _with_room(_for_europe(jobs))
    return FoundBoard(board, name_of(board, jobs), ours, tech_only)


def _with_room(jobs: list[NormalizedJob]) -> tuple[list[NormalizedJob], bool]:
    """All the jobs of an employer, or of a very large one only those in software, data and AI.
    And whether it's the latter."""
    if len(jobs) <= MOST_JOBS:
        return jobs, False
    return [job for job in jobs if is_tech(job.title)], True


def _for_europe(jobs: Iterable[NormalizedJob]) -> list[NormalizedJob]:
    """The ones we'd keep. Some boards list a job once for each of its places."""
    kept: dict[tuple[str, str], NormalizedJob] = {}
    for job in jobs:
        if for_europe(job) and not is_open_application(job.title):
            kept.setdefault((job.title, job.description_html), job)
    return list(kept.values())


def name_of(board: Board, jobs: list[NormalizedJob]) -> str:
    """The employer's name as the board gives it, or else as the ads spell it."""
    named = Counter(job.company_name for job in jobs if job.company_name)
    if named:
        return named.most_common(1)[0][0]
    token = board.token.split(".")[0]
    ads = [html_to_text(job.description_html) for job in jobs[:20]]
    if spelled := Counter(words for ad in ads for words in _spelled_in(ad, token)):
        return spelled.most_common(1)[0][0]
    words = re.split(r"[^A-Za-z0-9]+", token)
    return " ".join(word.capitalize() for word in words if word) or board.token


def _spelled_in(text: str, token: str) -> list[str]:
    """Up to four words in a row that make up the name in the address: "Grafana Labs" for
    grafanalabs."""
    whole = re.sub(r"[^a-z0-9]", "", token.lower())
    names = {whole, re.sub(r"(oyj?|inc|hq|careers|jobs)$", "", whole)} - {""}
    words = _WORD.findall(text)
    letters = [fold(word).replace(" ", "") for word in words]
    return [
        " ".join(words[start : start + many])
        for start in range(len(words))
        if letters[start] and any(name.startswith(letters[start]) for name in names)
        for many in range(1, 5)
        if "".join(letters[start : start + many]) in names
    ]


# Not the parts of a web address or an email address, where names are in lower case.
_WORD = re.compile(r"(?<![\w@./-])[^\W_](?:[\w&+-]*[^\W_])?(?![\w@/]|\.\w)")


def _slug_for(board: Board) -> str:
    """greenhouse-wolt, or teamtailor-career-eficode-com-1a2b3c when the token had to change."""
    token = re.sub(r"[^a-z0-9]+", "-", board.token.lower()).strip("-")
    if token != board.token.lower():
        token = f"{token}-{hashlib.sha256(board.token.encode()).hexdigest()[:6]}"
    return f"{board.ats}-{token}"
