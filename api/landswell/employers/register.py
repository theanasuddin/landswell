"""The Finnish business register, which anyone may ask without a key."""

import re
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass
from typing import Any, Literal

import httpx

from landswell.employers.names import key_for, site_of
from landswell.sources.base import USER_AGENT
from landswell.sources.text import fold

ADDRESS = "https://avoindata.prh.fi/opendata-ytj-api/v3/companies"
PAGE = "https://tietopalvelu.ytj.fi/yritys/{number}"
_ENGLISH = "3"
# What the register's short names for bad news stand for.
Trouble = Literal["bankruptcy", "liquidation", "restructuring"]
_TROUBLES: Mapping[str, Trouble] = {
    "KONK": "bankruptcy", "SELTILA": "liquidation", "SANE": "restructuring",
}  # fmt: skip

# For the person. It's nothing to write to the employer about.
TROUBLES: Mapping[Trouble, str] = {
    "bankruptcy": "The business register says that they've been declared bankrupt.",
    "liquidation": "The business register says that the company is being wound up.",
    "restructuring": "The business register says that they're in restructuring because of debts.",
}


@dataclass(frozen=True)
class Registered:
    """What it says about one company."""

    # The business ID, which finds it again.
    number: str
    name: str
    # "2014-03-01"
    since: str | None = None
    town: str | None = None
    # "Computer programming activities"
    does: str | None = None
    website: str | None = None
    trouble: Trouble | None = None

    @property
    def url(self) -> str:
        return PAGE.format(number=self.number)

    @property
    def lines(self) -> list[str]:
        """In sentences like the other notes."""
        since = self.since and self.since[:4]
        where = f" in {self.town}" if self.town else ""
        found = [f"They've been registered{where} since {since}."] if since else []
        if self.does:
            found.append(f"The register lists their line of business as \u201c{self.does}\u201d.")
        return found


async def look_up(
    client: httpx.AsyncClient, name: str, *, towns: Collection[str] = (), site: str | None = None
) -> Registered | None:
    """The company with exactly this name. When several have it, the website or the town decides,
    and when those don't, it's nobody: the wrong company would be worse than none."""
    answer = await client.get(
        ADDRESS, params={"name": name}, headers={"User-Agent": USER_AGENT}, timeout=10.0
    )
    answer.raise_for_status()
    companies = answer.json().get("companies") or []
    found = [
        _read(each)
        for each in companies
        if not each.get("endDate") and any(key_for(said) == key_for(name) for said in _names(each))
    ]
    if site and (theirs := [each for each in found if each.website and _is_on(each, site)]):
        found = theirs
    elif len(found) > 1:
        here = {fold(town) for town in towns}
        found = [each for each in found if each.town and fold(each.town) in here]
    return found[0] if len(found) == 1 else None


def _is_on(company: Registered, site: str) -> bool:
    return site_of(company.website or "") == site_of(site)


def _now[T: Mapping[str, Any]](each: Iterable[T] | None) -> list[T]:
    return [one for one in each or () if not one.get("endDate")]


def _names(company: Mapping[str, Any]) -> list[str]:
    return [str(each.get("name") or "") for each in _now(company.get("names"))]


def _read(company: Mapping[str, Any]) -> Registered:
    number = company.get("businessId") or {}
    line = (company.get("mainBusinessLine") or {}).get("descriptions") or []
    places = [
        office.get("city")
        for address in company.get("addresses") or []
        for office in address.get("postOffices") or []
    ]
    website = ((company.get("website") or {}).get("url") or "").strip()
    troubles = {each.get("type") for each in _now(company.get("companySituations"))}
    return Registered(
        number=str(number.get("value") or ""),
        name=next(iter(_names(company)), ""),
        since=str(number.get("registrationDate") or company.get("registrationDate") or "") or None,
        town=next((str(place).title() for place in places if place), None),
        does=next(
            (str(each["description"]) for each in line if each.get("languageCode") == _ENGLISH),
            None,
        ),
        website=re.sub(r"^(?!https?://)", "https://", website) if "." in website else None,
        # The worst one, when there are several.
        trouble=next((what for short, what in _TROUBLES.items() if short in troubles), None),
    )
