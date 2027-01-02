"""A search on the web, at Tavily. It works without a key, a few times an hour. With a key
(`TAVILY_API_KEY`) there are a thousand searches a month for nothing."""

from dataclasses import dataclass
from datetime import date
from email.utils import parsedate_to_datetime

import httpx

from landswell.core.config import Settings
from landswell.employers.names import key_for, site_of
from landswell.sources.base import USER_AGENT
from landswell.sources.text import fold

ADDRESS = "https://api.tavily.com/search"
MOST = 6
# The ads of many employers, and pages that only people who sign in can read.
ELSEWHERE = [
    *("linkedin.com", "indeed.com", "glassdoor.com", "facebook.com", "instagram.com", "x.com"),
    *("twitter.com", "tiktok.com", "youtube.com", "pinterest.com", "reddit.com", "duunitori.fi"),
    *("jobly.fi", "oikotie.fi", "thehub.io", "jooble.org", "careerjet.fi", "wikipedia.org"),
    "arbetsformedlingen.se",
]


@dataclass(frozen=True)
class Hit:
    url: str
    title: str
    # A few lines of the page, chosen by the search engine.
    text: str
    published_on: date | None = None


async def look_up(client: httpx.AsyncClient, settings: Settings, name: str) -> list[Hit]:
    """Pages that name this employer. Nothing but its name leaves our server."""
    key = settings.tavily_api_key
    who = (
        {"Authorization": f"Bearer {key.get_secret_value()}"}
        if key
        else {"X-Tavily-Access-Mode": "keyless"}
    )
    answer = await client.post(
        ADDRESS,
        json={
            "query": f'"{name}" company what they do customers news',
            "max_results": MOST,
            "exclude_domains": ELSEWHERE,
            "include_published_date": True,
        },
        headers={**who, "User-Agent": USER_AGENT},
        timeout=15.0,
    )
    answer.raise_for_status()
    # When there's nothing left for today, it answers with advice for programs. Only results count.
    results = answer.json().get("results")
    if not isinstance(results, list):
        return []
    found = [
        Hit(
            url=str(each.get("url") or ""),
            title=str(each.get("title") or "")[:160],
            text=str(each.get("content") or "").strip()[:2_000],
            published_on=_day(each.get("published_date")),
        )
        for each in results
        if isinstance(each, dict)
    ]
    wanted = f" {key_for(name).replace('-', ' ')} "
    return [
        hit
        for hit in found
        if hit.url.startswith("http")
        and hit.text
        and site_of(hit.url) not in ELSEWHERE
        and wanted in f" {fold(f'{hit.title} {hit.text}')} "
    ]


def _day(said: object) -> date | None:
    if not isinstance(said, str) or not said:
        return None
    try:
        return date.fromisoformat(said[:10])
    except ValueError:
        pass
    try:
        return parsedate_to_datetime(said).date()
    except (TypeError, ValueError):
        return None
