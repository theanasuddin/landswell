"""What a page about an employer says, and where it leads."""

import re
from collections.abc import Collection, Iterator
from dataclasses import dataclass
from datetime import date
from itertools import islice
from urllib.parse import urljoin, urlsplit

from lxml.etree import _Element

from landswell.ads.look import decoded
from landswell.ads.page import drop_noise
from landswell.ads.tidy import is_endless, parse_html, pieces_of, text_of
from landswell.core.outside import Page
from landswell.employers.names import site_of

MOST_TEXT = 12_000
MOST_LINKS = 24
_MOST_ANCHORS = 800
# The words of a link, or of its address, that lead to what an employer says about itself. The
# first ones say most.
_TELLING = tuple(
    re.compile(rf"(?<![a-zäöå])(?:{words})(?![a-zäöå])", re.IGNORECASE)
    for words in (
        r"about(?: ?us)?|who we are|what we do|our (?:story|company|work)|company|"
        r"tietoa(?: meistä)?|"
        r"meistä|yritys|yliopisto|om (?:oss|os)|über uns|unternehmen",
        r"customers?|clients?|cases?|references|case stud(?:y|ies)|customer stories|asiakkaat|"
        r"referenssit|kunder|kunden",
        r"products?|solutions?|services|platform|what we offer|tuotteet|ratkaisut|palvelut|"
        r"produkter|tjänster|produkte|lösungen|research|tutkimus|forskning|forschung",
        r"technology|tech|engineering|developers?|teknologia|teknik|technologie",
        r"culture|team|people|our values|how we work|life at [\w ]+|working (?:at|with us)|careers|"
        r"kulttuuri|ura|työpaikkana|kultur|karriär|karriere",
        r"news|newsroom|press(?: releases?)?|blog|stories|uutiset|ajankohtaista|nyheter|aktuelles",
        r"strategy|mission|vision|sustainability|strategia|vastuullisuus|strategi|hållbarhet",
    )
)
_USELESS = re.compile(
    r"privacy|cookie|terms|legal|log-?in|sign-?(?:in|up)|contact|cart|checkout|support|faq|help|"
    r"subscribe|newsletter|download|imprint|impressum|datenschutz|tietosuoja|evästee|yhteystie|"
    r"kirjaudu|integritet|kontakt|accessibility|saavutettavuus|sitemap|rss|feed|search|"
    r"\.(?:pdf|zip|png|jpe?g|svg|mp4|docx?|xlsx?|pptx?)$",
    re.IGNORECASE,
)
_PUBLISHED = re.compile(r'"datePublished"\s*:\s*"(\d{4}-\d\d-\d\d)')


@dataclass(frozen=True)
class WebLink:
    url: str
    says: str


@dataclass(frozen=True)
class WebPage:
    url: str
    title: str
    text: str
    # To other pages of the same site, the most telling ones first.
    links: tuple[WebLink, ...] = ()
    published_on: date | None = None


def read_web_page(opened: Page) -> WebPage | None:
    """None when it's no page in HTML, or when there's nothing to read on it."""
    if "html" not in opened.kind:
        return None
    page = parse_html(decoded(opened.content, opened.charset))
    body = None if page is None or is_endless(page) else page.find("body")
    if page is None or body is None:
        return None
    links = tuple(links_on(page, opened.url))
    title, summary = _title(page), _meta(page, "og:description", "description")
    published = _published(page, opened)
    drop_noise(body)
    lines = [piece.text for piece in pieces_of(body)]
    text = "\n".join(dict.fromkeys(line for line in [summary, *lines] if line))[:MOST_TEXT]
    return WebPage(opened.url, title, text, links, published) if text else None


def links_on(page: _Element, url: str, known: Collection[str] = ()) -> Iterator[WebLink]:
    """The pages of the same site that probably say something about the employer."""
    here, seen = site_of(url), {_same(url), *map(_same, known)}
    found: list[tuple[int, int, WebLink]] = []
    for place, link in enumerate(islice(page.iter("a"), _MOST_ANCHORS)):
        address = urljoin(url, (link.get("href") or "").strip()).split("#")[0]
        says = text_of(link)[:80] or (link.get("aria-label") or "").strip()[:80]
        parts = urlsplit(address)
        if parts.scheme not in ("http", "https") or site_of(address) != here or not says:
            continue
        if _same(address) in seen or _USELESS.search(f"{says} {parts.path}"):
            continue
        words = f"{says} | {re.sub(r'[/_-]+', ' ', parts.path)}"
        rank = next((rank for rank, each in enumerate(_TELLING) if each.search(words)), None)
        if rank is not None:
            seen.add(_same(address))
            # A page further up tells more than one article.
            deep = parts.path.strip("/").count("/")
            found.append((rank + 2 * deep, place, WebLink(address, says)))
    yield from (link for _, _, link in sorted(found, key=lambda each: each[:2])[:MOST_LINKS])


def _same(address: str) -> str:
    parts = urlsplit(address)
    host = (parts.hostname or "").removeprefix("www.")
    return f"{host}{parts.path.rstrip('/')}?{parts.query}".lower()


def _title(page: _Element) -> str:
    title = page.find(".//title")
    said = _meta(page, "og:title") or (text_of(title) if title is not None else "")
    return said[:160]


def _meta(page: _Element, *names: str) -> str:
    """What the page says about itself under the first of these names that it has."""
    found: dict[str, str] = {}
    for each in islice(page.iter("meta"), 200):
        said = " ".join((each.get("content") or "").split())[:500]
        for name in ("property", "name"):
            if said and (called := (each.get(name) or "").lower()):
                found.setdefault(called, said)
    return next((found[name] for name in names if name in found), "")


def _published(page: _Element, opened: Page) -> date | None:
    said = _meta(page, "article:published_time", "date")[:10]
    if not said and (match := _PUBLISHED.search(opened.content.decode("utf-8", "ignore"))):
        said = match[1]
    try:
        return date.fromisoformat(said)
    except ValueError:
        return None
