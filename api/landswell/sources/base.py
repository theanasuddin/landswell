"""What every connector returns, and the HTTP client they share.

Each connector reads one employer's public job board and turns its postings into
`NormalizedJob`s. Connectors don't touch the database; `landswell.jobs.ingest` does that.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from email.utils import parsedate_to_datetime
from typing import Any, Literal, Protocol, runtime_checkable

import httpx

from landswell import SITE, __version__
from landswell.tasks.errors import TaskError

Ats = Literal[
    "greenhouse",
    "lever",
    "ashby",
    "recruitee",
    "teamtailor",
    "workable",
    "smartrecruiters",
    "personio",
]
# The way each of them writes its name.
SYSTEMS: dict[Ats, str] = {
    "greenhouse": "Greenhouse",
    "lever": "Lever",
    "ashby": "Ashby",
    "recruitee": "Recruitee",
    "teamtailor": "Teamtailor",
    "workable": "Workable",
    "smartrecruiters": "SmartRecruiters",
    "personio": "Personio",
}
# Places where many employers advertise, and that let others read what's there.
Site = Literal["platsbanken", "himalayas", "valtiolle", "kuntarekry"]
SITES: dict[Site, str] = {
    "platsbanken": "Platsbanken",
    "himalayas": "Himalayas",
    "valtiolle": "Valtiolle.fi",
    "kuntarekry": "Kuntarekry",
}
Source = Ats | Site
Region = Literal["us", "eu"]
WorkMode = Literal["onsite", "hybrid", "remote"]
EmploymentType = Literal["full_time", "part_time", "contract", "internship", "thesis"]

# Honest identification: who we are and where to read about it.
USER_AGENT = f"Landswell/{__version__} (+{SITE})"
TIMEOUT = httpx.Timeout(20.0, connect=10.0)


@dataclass(frozen=True)
class Board:
    """One employer's job board on one ATS."""

    ats: Ats
    token: str
    region: Region = "us"

    @property
    def system(self) -> str:
        return SYSTEMS[self.ats]


@dataclass
class NormalizedJob:
    source: Source
    external_id: str
    title: str
    url: str
    description_html: str = ""
    apply_url: str | None = None
    company_name: str | None = None
    department: str | None = None
    # Each place the job is offered, as the board wrote it.
    locations: list[str] = field(default_factory=list)
    # ISO country codes the board gave as structured data, if any.
    country_codes: list[str] = field(default_factory=list)
    work_mode: WorkMode | None = None
    employment_type: EmploymentType | None = None
    language: str | None = None
    published_at: datetime | None = None
    # The last day to apply, where it stands beside the ad.
    closes_on: date | None = None
    # And what it pays, the way landswell.reading.salary.Salary has it.
    salary: dict[str, Any] | None = None
    # When the ad ends by itself, without a word about it.
    ends_at: datetime | None = None
    # False when a board's list comes without the ads and this one hasn't been opened.
    opened: bool = True
    # The posting as the board sent it, minus the long text fields.
    raw: dict[str, Any] = field(default_factory=dict)


class SourceError(TaskError):
    """The board couldn't be read. The message is shown to people, so keep it plain."""


class BoardNotFound(SourceError):
    def __init__(self, board: Board) -> None:
        super().__init__(
            f"{board.system} has no job board called '{board.token}'.", retryable=False
        )


class JobSource(Protocol):
    def board_url(self, board: Board) -> str: ...

    async def fetch(self, client: httpx.AsyncClient, board: Board) -> list[NormalizedJob]: ...


@runtime_checkable
class OpensAds(Protocol):
    """A system whose list of jobs comes without the ads, which then get opened one by one."""

    async def open_ad(
        self, client: httpx.AsyncClient, board: Board, job: NormalizedJob
    ) -> NormalizedJob | None: ...


@dataclass
class Reading:
    """What a site tells when it's asked what's new."""

    jobs: list[NormalizedJob]
    # Ads that have been taken down, by the site's own ID.
    gone: set[str] = field(default_factory=set[str])
    # Ads that we have, and that are still up.
    still_up: set[str] = field(default_factory=set[str])
    # The next reading begins here.
    read_to: datetime | None = None
    # True while there's more to read at once.
    more: bool = False
    # How long to wait for the next one, where that's not as long as for every board.
    rest: timedelta | None = None


class JobSite(Protocol):
    """A site with the jobs of many employers. Most have too many to ask for everything each time
    and tell what has changed since `read_to`. `known` are the ads that we have from it and that
    were up the last time, by the site's own ID, with when that was."""

    async def read(
        self,
        client: httpx.AsyncClient,
        read_to: datetime | None,
        now: datetime,
        known: Mapping[str, datetime],
    ) -> Reading: ...


ClientFactory = Callable[[], httpx.AsyncClient]


def make_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(
        timeout=TIMEOUT,
        headers={"User-Agent": USER_AGENT, "Accept": "application/json, application/xml;q=0.9"},
        follow_redirects=True,
    )


class NotThere(SourceError):
    """A page that doesn't exist, or not any more."""


async def get(client: httpx.AsyncClient, url: str, board: Board) -> httpx.Response:
    """GET from a job board, with the error handling every connector wants."""
    try:
        return await ask(client, url, board.system)
    except NotThere as exc:
        raise BoardNotFound(board) from exc


async def ask(client: httpx.AsyncClient, url: str, name: str) -> httpx.Response:
    """GET from a service with this name."""
    try:
        response = await client.get(url)
    except httpx.TimeoutException as exc:
        raise SourceError(f"{name} didn't answer in time.") from exc
    except httpx.HTTPError as exc:
        raise SourceError(f"We couldn't reach {name}.") from exc
    if response.status_code in (404, 410):
        raise NotThere(f"{name} has no such page.", retryable=False)
    if response.status_code == 429:
        raise SourceError(f"{name} asked us to slow down.")
    if response.status_code >= 500:
        raise SourceError(f"{name} had a problem on its side (status {response.status_code}).")
    if response.status_code >= 400:
        raise SourceError(
            f"{name} refused the request (status {response.status_code}).", retryable=False
        )
    return response


def without(payload: dict[str, Any], *keys: str) -> dict[str, Any]:
    return {key: value for key, value in payload.items() if key not in keys}


def join_place(*parts: object) -> str:
    """Join a place's name, city and country, skipping parts the text already says
    ("Minneapolis, USA" plus "Minneapolis" plus "USA" is just "Minneapolis, USA")."""
    text = ""
    for part in parts:
        if not isinstance(part, str) or not part.strip():
            continue
        part = part.strip()
        if part.casefold() in text.casefold():
            continue
        text = f"{text}, {part}" if text else part
    return text


def first_text(*values: object) -> str | None:
    for value in values:
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def parse_time(value: object) -> datetime | None:
    """Read the timestamps boards send: ISO 8601, RFC 822, epoch milliseconds or
    Recruitee's "2026-05-29 12:07:10 UTC"."""
    if value is None or value == "":
        return None
    try:
        if isinstance(value, int | float):
            return datetime.fromtimestamp(value / 1000, UTC)
        if not isinstance(value, str):
            return None
        text = value.strip()
        if text.endswith(" UTC"):
            return datetime.strptime(text, "%Y-%m-%d %H:%M:%S UTC").replace(tzinfo=UTC)
        if text[:1].isdigit():
            parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        else:
            parsed = parsedate_to_datetime(text)
    except (ValueError, TypeError, OverflowError):
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)
