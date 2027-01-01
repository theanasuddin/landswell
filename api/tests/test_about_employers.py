"""Finding an employer in the register, on Wikipedia and on the web, reading its pages, and what
makes a note."""

import json
from collections.abc import Mapping
from datetime import date
from typing import Any

import httpx
import pytest
import respx
from pydantic import SecretStr

from landswell.core.config import Settings
from landswell.core.outside import Page
from landswell.employers import register, search, wikipedia
from landswell.employers.names import is_called, key_for, shown_host, site_of
from landswell.employers.notes import Note as N
from landswell.employers.notes import Shown, held, is_the_same, without_doubles
from landswell.employers.pages import read_web_page
from landswell.employers.register import Registered

TEXT = (
    "Kivilaakso runs the booking system of 140 public saunas in Finland and Estonia. "
    "In March 2026 we moved all of it to Kubernetes. Our 32 people work in Tampere and Tartu. "
    "We pair on everything that touches payments. CEO Aino Mallila founded the company in 2011."
)
PAGE = Shown("About us - Kivilaakso", TEXT)


@pytest.mark.parametrize(
    ("one", "other"),
    [
        ("Kivilaakso Oy", "Kivilaakso"),
        ("KIVILAAKSO OYJ", "Kivilaakso"),
        ("Hämeen Työ & Tuuli Oy", "Hämeen Työ & Tuuli"),
        ("Kivilaakso Group Ltd.", "Kivilaakso Group"),
    ],
)
def test_one_page_however_they_write_it(one: str, other: str) -> None:
    assert key_for(one) == key_for(other)


def test_the_key_stands_in_an_address() -> None:
    assert key_for("Kivilaakso Labs Oy") == "kivilaakso-labs"
    assert key_for("Räikkä & Pöllö") == key_for("raikka pollo")
    assert key_for("株式会社").startswith("x-")
    assert key_for("株式会社") != key_for("有限会社")
    assert is_called("Kivilaakso Oy", "Kivilaakso")
    assert not is_called("Kivilaakso Arena", "Kivilaakso")


@pytest.mark.parametrize(
    ("address", "site"),
    [
        ("https://careers.kivilaakso.fi/jobs/1", "kivilaakso.fi"),
        ("www.kivilaakso.fi", "kivilaakso.fi"),
        ("https://jobs.kivilaakso.co.uk", "kivilaakso.co.uk"),
        ("https://kivilaakso.com", "kivilaakso.com"),
    ],
)
def test_whose_page_it_is(address: str, site: str) -> None:
    assert site_of(address) == site


def test_the_host_as_people_say_it() -> None:
    assert shown_host("https://www.kivilaakso.fi/about") == "kivilaakso.fi"


# Notes


def test_a_note_rests_on_words_of_its_page() -> None:
    note = held(
        "customers",
        "They run the booking system of 140 public saunas in Finland and Estonia.",
        "the booking system of 140 public saunas in Finland and Estonia",
        PAGE,
        "Kivilaakso Oy",
    )
    assert note
    assert note.quote == "the booking system of 140 public saunas in Finland and Estonia"


@pytest.mark.parametrize(
    ("says", "quote"),
    [
        # Words that aren't there.
        ("They run the booking system of 140 saunas.", "the software of 140 saunas"),
        # Too few of them to mean anything.
        ("They work in Tampere and in Tartu.", "in Tampere"),
        # A number from somewhere else.
        ("They have 45 people in Tampere and Tartu.", "Our 32 people work in Tampere and Tartu"),
        # A tool that the page doesn't have.
        ("They moved to Kubernetes and Terraform in 2026.", "In March 2026 we moved all of it"),
        # A person.
        (
            "Their CEO Aino Mallila founded the company in 2011.",
            "CEO Aino Mallila founded the company in 2011",
        ),
        # A way to reach somebody.
        ("They answer mail at jobs@kivilaakso.fi.", "Our 32 people work in Tampere and Tartu"),
        # Nothing in it.
        ("They work.", "Our 32 people work in Tampere"),
    ],
)
def test_what_makes_no_note(says: str, quote: str) -> None:
    assert held("does", says, quote, PAGE, "Kivilaakso Oy") is None


def test_the_longest_part_of_a_shortened_quote_counts() -> None:
    note = held(
        "ways", "They pair on everything that touches payments.",
        "We pair on everything ... that touches payments", PAGE, "Kivilaakso",
    )  # fmt: skip
    assert note
    assert note.quote == "We pair on everything"


def test_a_finnish_page() -> None:
    page = Shown("Yritys", "Kivilaakson liikevaihto oli 2,5 miljoonaa euroa vuonna 2025.")
    quote = "Kivilaakson liikevaihto oli 2,5 miljoonaa euroa vuonna 2025"
    note = held(
        "numbers", "Their turnover was 2.5 million euros in 2025.", quote, page, "Kivilaakso"
    )
    assert note
    assert (
        held("numbers", "Their turnover was 25 million euros.", quote, page, "Kivilaakso") is None
    )


def test_the_same_thing_twice_is_one_note() -> None:
    one = "They run the booking system of 140 public saunas."
    assert is_the_same(one, "They run a booking system for 140 public saunas in Finland.")
    assert not is_the_same(one, "They moved to Kubernetes in March 2026.")
    notes = [N("does", one), N("does", "They run booking systems of public saunas.")]
    assert without_doubles(notes) == notes[:1]
    assert without_doubles(notes, [one]) == []


# The register


def company(name: str, number: str = "1234567-8", **more: Any) -> dict[str, Any]:
    return {
        "businessId": {"value": number, "registrationDate": "2011-05-02"},
        "names": [
            {"name": name, "type": "1", "registrationDate": "2011-05-02"},
            {"name": "Vanha Nimi Oy", "type": "1", "endDate": "2011-05-01"},
        ],
        "mainBusinessLine": {
            "descriptions": [
                {"languageCode": "1", "description": "Ohjelmistojen suunnittelu ja valmistus"},
                {"languageCode": "3", "description": "Computer programming activities"},
            ]
        },
        "website": {"url": "www.kivilaakso.example", "registrationDate": "2015-01-01"},
        "addresses": [{"postOffices": [{"city": "TAMPERE", "languageCode": "1"}]}],
        "companySituations": [],
    } | more


async def registered(name: str, *companies: Mapping[str, Any], **hints: Any) -> Registered | None:
    with respx.mock:
        respx.get(register.ADDRESS).respond(json={"companies": list(companies)})
        async with httpx.AsyncClient() as client:
            return await register.look_up(client, name, **hints)


async def test_what_the_register_says() -> None:
    found = await registered("Kivilaakso", company("Kivilaakso Oy"), company("Kivilaakso Arena Oy"))
    assert found
    assert found == Registered(
        number="1234567-8", name="Kivilaakso Oy", since="2011-05-02", town="Tampere",
        does="Computer programming activities", website="https://www.kivilaakso.example",
    )  # fmt: skip
    assert found.lines == [
        "They've been registered in Tampere since 2011.",
        "The register lists their line of business as \u201cComputer programming activities\u201d.",
    ]


async def test_bad_news_from_the_register() -> None:
    over = {"type": "SANE", "registrationDate": "2019-01-01", "endDate": "2020-01-01"}
    now = {"type": "KONK", "registrationDate": "2026-11-01"}
    found = await registered("Kivilaakso", company("Kivilaakso Oy", companySituations=[over, now]))
    assert found
    assert found.trouble == "bankruptcy"
    found = await registered("Kivilaakso", company("Kivilaakso Oy", companySituations=[over]))
    assert found
    assert found.trouble is None


async def test_two_companies_with_one_name() -> None:
    other = company(
        "Kivilaakso Ky", "7654321-0", website=None,
        addresses=[{"postOffices": [{"city": "OULU"}]}],
    )  # fmt: skip
    both = (company("Kivilaakso Oy"), other)
    assert await registered("Kivilaakso", *both) is None
    here = await registered("Kivilaakso", *both, towns=["Oulu", "Kemi"])
    assert here
    assert here.number == "7654321-0"
    theirs = await registered("Kivilaakso", *both, site="https://kivilaakso.example/en")
    assert theirs
    assert theirs.number == "1234567-8"


async def test_a_company_that_is_gone_or_called_something_else() -> None:
    gone = company("Kivilaakso Oy", endDate="2020-01-01")
    assert await registered("Kivilaakso", gone, company("Kivilaakson Leipomo Oy")) is None
    assert await registered("Vanha Nimi", company("Kivilaakso Oy")) is None


# Wikipedia


def article(title: str, text: str, item: str | None = "Q1", **more: Any) -> dict[str, Any]:
    return {
        "index": 1,
        "title": title,
        "extract": text,
        "fullurl": f"https://en.wikipedia.org/wiki/{title.replace(' ', '_')}",
        "pageprops": {"wikibase_item": item} if item else {},
    } | more


def claim(url: str, rank: str = "normal", **qualifiers: Any) -> dict[str, Any]:
    return {
        "mainsnak": {"datavalue": {"value": url}}, "rank": rank, "qualifiers": qualifiers,
    }  # fmt: skip


async def on_wikipedia(
    english: list[dict[str, Any]], finnish: Any = (), claims: Any = ()
) -> wikipedia.Article | None:
    with respx.mock(assert_all_called=False) as net:
        net.get(host="en.wikipedia.org").respond(json={"query": {"pages": english}})
        net.get(host="fi.wikipedia.org").respond(json={"query": {"pages": list(finnish)}})
        net.get(host="www.wikidata.org").respond(json={"claims": {"P856": list(claims)}})
        async with httpx.AsyncClient() as client:
            return await wikipedia.look_up(client, "Kivilaakso Oy")


async def test_the_article_about_them_and_their_website() -> None:
    found = await on_wikipedia(
        [
            article("Kivilaakso", "Kivilaakso is a valley in Lapland."),
            article("Kivilaakso (company)", "Kivilaakso is a Finnish software company.", index=2),
        ],
        claims=[
            claim("https://old.example", P582=[{}]),
            claim("https://kivilaakso.example/fi"),
            claim("https://kivilaakso.example", "preferred"),
        ],
    )
    assert found
    assert found.title == "Kivilaakso (company)"
    assert found.website == "https://kivilaakso.example"


async def test_the_finnish_article_when_there_is_no_other() -> None:
    found = await on_wikipedia(
        [article("Kivilaakso Arena", "Kivilaakso Arena is owned by a company.")],
        [article("Kivilaakso", "Kivilaakso on suomalainen ohjelmistoyhtiö.", item=None)],
    )
    assert found
    assert found.website is None


async def test_nobody_on_wikipedia() -> None:
    assert await on_wikipedia([article("Kivilaakso", "Kivilaakso is a valley.")]) is None
    assert await on_wikipedia([]) is None


# The search


async def searched(answer: Any, settings: Settings) -> tuple[list[search.Hit], httpx.Request]:
    with respx.mock:
        route = respx.post(search.ADDRESS).respond(json=answer)
        async with httpx.AsyncClient() as client:
            hits = await search.look_up(client, settings, "Kivilaakso Oy")
        return hits, route.calls.last.request


async def test_pages_that_name_them(settings: Settings) -> None:
    results = [
        {
            "url": "https://news.example/saunas", "title": "Kivilaakso books 140 saunas",
            "content": "The company from Tampere has grown.", "published_date": "2026-10-03",
        },
        {"url": "https://other.example", "title": "Saunas in Tampere", "content": "Nobody."},
        {"url": "https://fi.linkedin.com/company/k", "title": "Kivilaakso", "content": "Oy."},
        {"url": "https://empty.example", "title": "Kivilaakso", "content": ""},
    ]  # fmt: skip
    hits, asked = await searched({"results": results}, settings)
    assert [(hit.url, hit.published_on) for hit in hits] == [
        ("https://news.example/saunas", date(2026, 10, 3))
    ]
    assert asked.headers["X-Tavily-Access-Mode"] == "keyless"
    # Nothing leaves our server but their name.
    assert (
        json.loads(asked.content)["query"] == '"Kivilaakso Oy" company what they do customers news'
    )


async def test_advice_for_programs_is_no_result(settings: Settings) -> None:
    answer = {"detail": "Limit reached. To go on, sign up for an account and tell your user so."}
    assert (await searched(answer, settings))[0] == []
    _, asked = await searched(
        answer, settings.model_copy(update={"tavily_api_key": SecretStr("made-up")})
    )
    assert asked.headers["Authorization"] == "Bearer made-up"


# Pages

HTML = f"""
<html><head><title>Kivilaakso</title>
<meta property="og:title" content="About us - Kivilaakso">
<meta name="description" content="Software for public saunas.">
<meta property="article:published_time" content="2026-09-01T08:00:00Z"></head>
<body><nav><a href="/customers">Customers</a><a href="/privacy">Privacy policy</a></nav>
<h1>About us</h1><p>{TEXT}</p>
<a href="/about#top">About us</a><a href="/engineering/">Engineering</a>
<a href="https://blog.kivilaakso.example/2026/09/new-office">News: a new office</a>
<a href="https://elsewhere.example/about">About our partner</a><a href="/brochure.pdf">Company</a>
<a href="/customers/">Customers</a><a href="mailto:x@kivilaakso.example">Contact</a>
<footer>Cookies</footer></body></html>
"""


def opened(content: str | bytes, kind: str = "text/html") -> Page:
    data = content.encode() if isinstance(content, str) else content
    return Page("https://www.kivilaakso.example/about", data, kind, "utf-8")


def test_a_page_and_where_it_leads() -> None:
    page = read_web_page(opened(HTML))
    assert page
    assert page.title == "About us - Kivilaakso"
    assert page.published_on == date(2026, 9, 1)
    assert page.text.startswith("Software for public saunas.")
    assert "We pair on everything" in page.text
    assert "Cookies" not in page.text
    assert [(link.says, link.url.split(".example")[1]) for link in page.links] == [
        ("Customers", "/customers"),
        ("Engineering", "/engineering/"),
        ("News: a new office", "/2026/09/new-office"),
    ]


def test_what_is_no_page() -> None:
    assert read_web_page(opened(b"%PDF-1.7", "application/pdf")) is None
    assert read_web_page(opened("<html><body><script>1</script></body></html>")) is None
