"""What Wikipedia says about an employer, and its official website according to Wikidata."""

import re
from dataclasses import dataclass
from typing import Any

import httpx

from landswell.employers.names import key_for
from landswell.sources.base import USER_AGENT

# English first. The Finnish one knows many employers that the English one doesn't.
LANGUAGES = ("en", "fi")
_WIKIDATA = "https://www.wikidata.org/w/api.php"
_WEBSITE, _UNTIL = "P856", "P582"
MOST_TEXT = 4_000
# The name of a place, a person or a song isn't what anyone applies to.
_AN_EMPLOYER = re.compile(
    r"\b(?:compan(?:y|ies)|corporation|conglomerate|firm|start-?up|business|enterprise|group|"
    r"universit(?:y|ies)|college|school|institut(?:e|ion)|agency|authority|ministry|organi[sz]ation|"
    r"association|foundation|cooperative|bank|insurer|insurance|retailer|manufacturer|supplier|"
    r"producer|provider|developer|publisher|studio|operator|airline|broadcaster|newspaper|hospital|"
    r"consultancy|subsidiary|municipality|centre|center|union|service)\b|"
    # These stand at the end of a longer word as well: "ohjelmistoyhtiö".
    r"yhtiö|yrity[sk]|konserni|yliopisto|korkeakoulu|virasto|laitos|säätiö|osuusku|pankki|järjestö|"
    r"keskus|ministeriö|valmistaja|kunta\b|kaupunki\b",
    re.IGNORECASE,
)
_IN_BRACKETS = re.compile(r"\s*\([^)]*\)$")


@dataclass(frozen=True)
class Article:
    title: str
    url: str
    # Its first paragraphs.
    text: str
    website: str | None = None


async def look_up(client: httpx.AsyncClient, name: str) -> Article | None:
    """The article about this very employer, or None."""
    for language in LANGUAGES:
        found = await _ask(
            client,
            f"https://{language}.wikipedia.org/w/api.php",
            action="query", generator="search", gsrsearch=name, gsrlimit=4,
            prop="extracts|pageprops|info", inprop="url", exintro=1, explaintext=1, exlimit=4,
            redirects=1,
        )  # fmt: skip
        pages = sorted(
            (found.get("query") or {}).get("pages") or [], key=lambda page: page.get("index", 9)
        )
        for page in pages:
            title, text = str(page.get("title") or ""), str(page.get("extract") or "").strip()
            props = page.get("pageprops") or {}
            same = key_for(_IN_BRACKETS.sub("", title)) == key_for(name)
            # The first sentence says what it is.
            if same and "disambiguation" not in props and _AN_EMPLOYER.search(text[:400]):
                website = await _website(client, props.get("wikibase_item"))
                return Article(title, str(page.get("fullurl") or ""), text[:MOST_TEXT], website)
    return None


async def _website(client: httpx.AsyncClient, item: str | None) -> str | None:
    if not item:
        return None
    found = await _ask(client, _WIKIDATA, action="wbgetclaims", entity=item, property=_WEBSITE)
    claims = [
        claim
        for claim in (found.get("claims") or {}).get(_WEBSITE) or []
        if claim.get("rank") != "deprecated" and _UNTIL not in (claim.get("qualifiers") or {})
    ]
    claims.sort(key=lambda claim: claim.get("rank") != "preferred")
    for claim in claims:
        value = ((claim.get("mainsnak") or {}).get("datavalue") or {}).get("value")
        if isinstance(value, str) and value.startswith("http"):
            return value
    return None


async def _ask(client: httpx.AsyncClient, address: str, **params: str | int) -> dict[str, Any]:
    answer = await client.get(
        address,
        params={"format": "json", "formatversion": 2, **params},
        headers={"User-Agent": USER_AGENT},
        timeout=10.0,
    )
    answer.raise_for_status()
    return answer.json()
