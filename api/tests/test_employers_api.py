"""The page about an employer: reading up on them, one's own words, links and files, and notes
that are crossed out."""

import io
import json
import uuid
from collections.abc import AsyncIterator, Iterator
from typing import Any

import docx
import httpx
import pytest
import respx
from fastapi import FastAPI
from sqlalchemy import delete, func, select, update

from landswell.api.adding import open_outside
from landswell.core import outside
from landswell.core.config import Settings
from landswell.core.outside import Outside
from landswell.db.models import (
    Application,
    DemoVisitor,
    Employer,
    EmployerNote,
    EmployerSource,
    Job,
    ModelCall,
    Profile,
    Task,
)
from landswell.db.usage import DAILY_LIMITS
from landswell.demo import DEMO_PERSON
from landswell.employers import register, search
from landswell.employers.ahead import READ_EMPLOYER
from landswell.employers.service import read_behind
from landswell.employers.store import MOST_OWN_SOURCES, MOST_OWN_WORDS, read_known
from landswell.tasks.errors import TaskError
from tests.conftest import TokenFactory, auth
from tests.cv_helpers import CLOUDFLARE, GROQ, model_reply
from tests.files_helpers import PNG
from tests.jobs_helpers import an_ad
from tests.letter_helpers import BUSY, code
from tests.test_about_employers import company
from tests.web_helpers import Site, Sites

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("db")]

NAME = "Kivilaakso Oy"
PATH = "/employers/kivilaakso"
AD = (
    "<p>We look for a backend developer to work on the booking system of public saunas. You'll "
    "write services in Python and keep the data in PostgreSQL, together with three others.</p>"
    "<h3>You have</h3><ul><li>Two years of work with Python</li><li>SQL</li></ul>"
    "<p>Apply by email, and tell us in a few words what you've built so far. We answer everyone "
    "within two weeks and meet the first people online.</p>"
)
FRONT = """
<title>Kivilaakso</title><h1>Software for public saunas</h1>
<p>Kivilaakso runs the booking system of 140 public saunas in Finland and Estonia.</p>
<a href="/engineering">Engineering</a><a href="/customers">Customers</a>
"""
ENGINEERING = """
<title>Engineering at Kivilaakso</title><h1>How we work</h1>
<p>In March 2026 we moved all of it to Kubernetes. We pair on everything that touches payments.</p>
"""
FRONT_NOTE = {
    "about": "customers", "page": 1,
    "says": "They run the booking system of 140 public saunas in Finland and Estonia.",
    "quote": "the booking system of 140 public saunas in Finland and Estonia",
}  # fmt: skip
MADE_UP_NOTE = {
    "about": "does", "says": "They also heat 30 swimming pools in Estonia.", "page": 1,
    "quote": "heats 30 swimming pools",
}  # fmt: skip
MOVED = {
    "about": "tech", "page": 1, "says": "They moved all of it to Kubernetes in March 2026.",
    "quote": "In March 2026 we moved all of it to Kubernetes",
}  # fmt: skip
PAIRING = {
    "about": "ways", "page": 1, "says": "They pair on everything that touches payments.",
    "quote": "We pair on everything that touches payments",
}  # fmt: skip


def notes(*written: dict[str, Any], opens: list[int] = []) -> httpx.Response:  # noqa: B006
    return model_reply({"notes": list(written), "open": opens})


class Someone:
    def __init__(self, client: httpx.AsyncClient, token: str) -> None:
        self._client, self._headers = client, auth(token)

    async def ask(self, method: str, path: str, **more: Any) -> httpx.Response:
        return await self._client.request(method, path, headers=self._headers, **more)

    async def done(self, method: str, path: str, **body: Any) -> Any:
        response = await self.ask(method, path, json=body or None)
        assert response.is_success, response.text
        return response.json() if response.content else None

    async def add_job(self, title: str = "Backend developer", name: str = NAME) -> Any:
        return await self.done("POST", "/jobs", **an_ad(title, name, f"<h2>{title}</h2>{AD}"))

    async def read_up(self, path: str = PATH) -> list[Any]:
        response = await self.ask("POST", f"{path}/read-up")
        assert response.status_code == 200, response.text
        said = [line for line in response.text.splitlines() if line.startswith("data:")]
        return [json.loads(line.removeprefix("data:")) for line in said]

    async def page(self) -> Any:
        return await self.done("GET", PATH)


@pytest.fixture
def web(app: FastAPI) -> Sites:
    sites = Sites(
        {
            "https://www.kivilaakso.example": FRONT,
            "https://www.kivilaakso.example/": FRONT,
            "https://www.kivilaakso.example/engineering": ENGINEERING,
        }
    )

    async def ours() -> AsyncIterator[Outside]:
        async with Outside(sites) as it:
            yield it

    outside._RULES.clear()
    app.dependency_overrides[open_outside] = ours
    return sites


@pytest.fixture(autouse=True)
def net() -> Iterator[respx.MockRouter]:
    """The register knows them, and nobody else does."""
    with respx.mock(assert_all_called=False) as net:
        # The sites of these tests answer by themselves.
        net.route(url__regex=r"https?://(?:[a-z]+\.)?(?:kivilaakso\.example|127)").pass_through()
        net.get(register.ADDRESS).respond(json={"companies": [company(NAME)]})
        net.get(url__regex=r"https://\w+\.wikipedia\.org/.*").respond(json={})
        net.post(search.ADDRESS).respond(json={"results": []})
        net.post(GROQ).mock(return_value=BUSY)
        net.post(CLOUDFLARE, name="models").mock(
            side_effect=[notes(FRONT_NOTE, MADE_UP_NOTE, opens=[2]), notes(MOVED, PAIRING)]
        )
        yield net


@pytest.fixture
def mira(client: httpx.AsyncClient, make_token: TokenFactory, web: Sites) -> Someone:
    return Someone(client, make_token(user_id=uuid.uuid4()))


@pytest.fixture
def tove(client: httpx.AsyncClient, make_token: TokenFactory, web: Sites) -> Someone:
    return Someone(client, make_token(user_id=uuid.uuid4()))


def said(page: Any) -> list[str]:
    return [note["says"] for note in page["notes"]]


async def _rested(app: FastAPI) -> None:
    """A model that was busy isn't asked again for a minute."""
    async with app.state.sessionmaker() as session:
        await session.execute(delete(ModelCall))
        await session.commit()


async def test_nobody_we_know(mira: Someone) -> None:
    assert (await mira.ask("GET", PATH)).status_code == 404
    job = await mira.add_job()
    assert job["company"]["key"] == "kivilaakso"
    page = await mira.page()
    assert (page["name"], page["notes"], page["read_at"]) == (NAME, [], None)
    assert page["readings_left"] == DAILY_LIMITS["read_up"]


async def test_reading_up(mira: Someone, tove: Someone, web: Sites) -> None:
    await mira.add_job()
    states = await mira.read_up()
    now = states[-1]
    assert [step["title"] for step in now["steps"]] == [
        "Found them in the business register",
        "Read kivilaakso.example",
        "Wrote 1 note",
        "Read kivilaakso.example/engineering",
        "Wrote 2 notes",
    ]
    assert states[0]["being_read"]
    assert not now["being_read"]
    assert now["website"] == "https://www.kivilaakso.example"
    assert now["registered"]["town"] == "Tampere"
    # The one without words behind it isn't there.
    assert said(now) == [
        FRONT_NOTE["says"], MOVED["says"], PAIRING["says"],
        "They've been registered in Tampere since 2011.",
        "The register lists their line of business as \u201cComputer programming activities\u201d.",
    ]  # fmt: skip
    places = {source["id"]: source["place"] for source in now["sources"]}
    assert places[now["notes"][0]["source_id"]] == "kivilaakso.example"
    assert now["readings_left"] == DAILY_LIMITS["read_up"] - 1
    # Others who have a job there see the same notes, and nothing was asked twice.
    assert (await tove.ask("GET", PATH)).status_code == 404
    await tove.add_job("Data engineer", "KIVILAAKSO OY")
    theirs = await tove.page()
    assert said(theirs) == said(now)
    assert theirs["name"] == "KIVILAAKSO OY"
    assert theirs["readings_left"] == DAILY_LIMITS["read_up"]


async def test_no_model_has_time(mira: Someone, net: respx.MockRouter, app: FastAPI) -> None:
    await mira.add_job()
    net["models"].mock(return_value=BUSY)
    now = (await mira.read_up())[-1]
    assert now["problem"]
    assert now["read_at"] is None
    assert now["readings_left"] == DAILY_LIMITS["read_up"]
    # What was there before stays.
    await _rested(app)
    net["models"].mock(side_effect=[notes(FRONT_NOTE)])
    await mira.read_up()
    net["models"].mock(return_value=BUSY)
    assert FRONT_NOTE["says"] in said((await mira.read_up())[-1])


async def test_one_after_the_other(mira: Someone, app: FastAPI) -> None:
    await mira.add_job()
    async with app.state.sessionmaker() as session:
        session.add(Employer(key="kivilaakso", name=NAME, reading_since=func.now()))
        await session.commit()
    assert code(await mira.ask("POST", f"{PATH}/read-up")) == (409, "still_reading")
    assert (await mira.page())["readings_left"] == DAILY_LIMITS["read_up"]


async def test_todays_share(mira: Someone, net: respx.MockRouter) -> None:
    await mira.add_job()
    net["models"].mock(return_value=notes(FRONT_NOTE))
    for _ in range(DAILY_LIMITS["read_up"]):
        await mira.read_up()
    assert code(await mira.ask("POST", f"{PATH}/read-up")) == (429, "daily_limit")
    # Somebody else can still start one.
    assert not (await mira.page())["being_read"]


async def test_own_words_are_ones_own(mira: Someone, tove: Someone, app: FastAPI) -> None:
    job = await mira.add_job()
    await tove.add_job()
    text = "Their recruiter told me that they start a team in Oulu. I'd like 4,500 euros a month."
    page = await mira.done("PUT", f"{PATH}/own", text=text)
    assert page["own_words"] == text
    assert (await tove.page())["own_words"] == ""
    async with app.state.sessionmaker() as session:
        me = await session.scalar(select(Job.added_by).where(Job.id == job["id"]))
        assert me
        known = await read_known(session, me, NAME)
    # What they want to earn is between them and the employer.
    assert [str(line) for line in known.lines] == [
        "Your own notes: Their recruiter told me that they start a team in Oulu."
    ]
    assert (await mira.done("PUT", f"{PATH}/own", text=" "))["own_words"] == ""
    long = await mira.ask("PUT", f"{PATH}/own", json={"text": "a" * (MOST_OWN_WORDS + 1)})
    assert long.status_code == 422


async def test_an_employer_whose_ads_are_gone(mira: Someone, app: FastAPI) -> None:
    job = await mira.add_job()
    await mira.done("PUT", f"{PATH}/own", text="They asked me to apply again in May.")
    await mira.done("DELETE", f"/jobs/{job['id']}")
    assert (await mira.page())["own_words"]
    await mira.done("PUT", f"{PATH}/own", text="")
    assert (await mira.ask("GET", PATH)).status_code == 404


async def test_a_link_of_ones_own(
    mira: Someone, tove: Someone, web: Sites, net: respx.MockRouter
) -> None:
    await mira.add_job()
    await tove.add_job()
    net["models"].mock(side_effect=[notes(PAIRING), notes(MOVED)])
    link = {"url": "www.kivilaakso.example/engineering"}
    page = await mira.done("POST", f"{PATH}/links", **link)
    [source] = page["sources"]
    assert (source["kind"], source["mine"]) == ("link", True)
    assert source["title"] == "Engineering at Kivilaakso"
    assert said(page) == [PAIRING["says"]]
    assert said(await tove.page()) == []
    # Once more puts it in the place of the first.
    page = await mira.done("POST", f"{PATH}/links", **link)
    assert said(page) == [MOVED["says"]]
    [source] = page["sources"]
    path = f"{PATH}/sources/{source['id']}"
    assert (await tove.ask("DELETE", path)).status_code == 404
    page = await mira.done("DELETE", path)
    assert (page["sources"], page["notes"]) == ([], [])


async def test_a_link_that_leads_nowhere(mira: Someone, web: Sites, net: respx.MockRouter) -> None:
    await mira.add_job()
    web.pages["https://www.kivilaakso.example/short"] = Site("<p>Coming soon</p>")
    for address in (
        "kivilaakso.example/nothing",
        "www.kivilaakso.example/short",
        "http://127.0.0.1",
    ):
        answer = await mira.ask("POST", f"{PATH}/links", json={"url": address})
        assert code(answer) == (422, "cannot_read"), address
    net["models"].mock(return_value=BUSY)
    link = {"url": "https://www.kivilaakso.example/engineering"}
    assert code(await mira.ask("POST", f"{PATH}/links", json=link)) == (503, "models_busy")
    page = await mira.page()
    assert page["sources"] == []
    assert page["readings_left"] == DAILY_LIMITS["read_up"]


async def test_a_file_of_ones_own(mira: Someone, net: respx.MockRouter) -> None:
    await mira.add_job()
    brochure = docx.Document()
    brochure.add_heading("Kivilaakso in short")
    brochure.add_paragraph("In March 2026 we moved all of it to Kubernetes.")
    brochure.add_paragraph(
        "Ask Aino Mallila, aino@kivilaakso.example, +358 40 123 4567, for more about our work."
    )
    brochure.save(written := io.BytesIO())
    net["models"].mock(side_effect=[notes(MOVED)])
    file = ("Brochure.docx", written.getvalue())
    response = await mira.ask("POST", f"{PATH}/files", files={"file": file})
    page = response.json()
    assert response.status_code == 200, page
    [source] = page["sources"]
    assert (source["kind"], source["title"], source["place"]) == ("file", "Brochure.docx", None)
    assert said(page) == [MOVED["says"]]
    # Ways to reach somebody never leave our server.
    assert b"aino@" not in net["models"].calls.last.request.content
    picture = await mira.ask("POST", f"{PATH}/files", files={"file": ("a.png", PNG)})
    assert code(picture) == (422, "cannot_read")


async def test_room_for_so_many(mira: Someone, app: FastAPI) -> None:
    job = await mira.add_job()
    async with app.state.sessionmaker() as session:
        me = await session.scalar(select(Job.added_by).where(Job.id == job["id"]))
        session.add(Employer(key="kivilaakso", name=NAME))
        await session.flush()
        session.add_all(
            EmployerSource(
                employer_key="kivilaakso", user_id=me, kind="link", url=f"https://x.example/{n}"
            )
            for n in range(MOST_OWN_SOURCES)
        )
        await session.commit()
    link = {"url": "https://www.kivilaakso.example/engineering"}
    assert code(await mira.ask("POST", f"{PATH}/links", json=link)) == (409, "too_many_sources")


async def test_crossing_out_a_note(
    mira: Someone, tove: Someone, app: FastAPI, net: respx.MockRouter
) -> None:
    job = await mira.add_job()
    await tove.add_job()
    page = (await mira.read_up())[-1]
    wrong = page["notes"][1]
    page = await mira.done("PUT", f"{PATH}/notes/{wrong['id']}", struck=True)
    assert [note["says"] for note in page["notes"] if note["struck"]] == [MOVED["says"]]
    assert not any(note["struck"] for note in (await tove.page())["notes"])
    async with app.state.sessionmaker() as session:
        me = await session.scalar(select(Job.added_by).where(Job.id == job["id"]))
        assert me
        known = await read_known(session, me, NAME)
        lines = [line.text for line in known.lines]
    assert lines == [FRONT_NOTE["says"], PAIRING["says"]]
    # It stays out when somebody reads up on them again, also in other words.
    again = {**MOVED, "says": "All of it has been on Kubernetes since March 2026."}
    net["models"].mock(side_effect=[notes(opens=[2]), notes(again)])
    page = (await tove.read_up())[-1]
    struck = {note["says"]: note["struck"] for note in (await mira.page())["notes"]}
    assert struck[again["says"]]
    [note] = [note for note in (await mira.page())["notes"] if note["says"] == again["says"]]
    page = await mira.done("PUT", f"{PATH}/notes/{note['id']}", struck=False)
    assert not any(note["struck"] for note in page["notes"])
    missing = await mira.ask("PUT", f"{PATH}/notes/{uuid.uuid4()}", json={"struck": True})
    assert missing.status_code == 404


async def test_their_jobs(mira: Someone) -> None:
    first = await mira.add_job()
    second = await mira.add_job("Data engineer", "Kivilaakso")
    await mira.add_job("Cook", "Kivilaakson Keittiö Oy")
    await mira.done("PUT", f"/jobs/{first['id']}/saved")
    jobs = (await mira.done("GET", f"{PATH}/jobs"))["items"]
    assert [job["id"] for job in jobs] == [first["id"], second["id"]]
    assert jobs[0]["application"]["stage"] == "saved"


# Behind the scenes


async def _save(someone: Someone) -> int:
    job = await someone.add_job()
    await someone.done("PUT", f"/jobs/{job['id']}/saved")
    return job["id"]


async def test_saving_a_job_has_someone_read_up(
    mira: Someone, tove: Someone, app: FastAPI, settings: Settings,
    monkeypatch: pytest.MonkeyPatch, web: Sites,
) -> None:  # fmt: skip
    await _save(mira)
    await _save(tove)
    async with app.state.sessionmaker() as session:
        [task] = await session.scalars(select(Task).where(Task.kind == READ_EMPLOYER))
    assert task.payload["name"] == NAME
    monkeypatch.setattr("landswell.employers.service.Outside", lambda: Outside(web))
    who = uuid.UUID(task.payload["user_id"])
    assert await read_behind(app.state.sessionmaker, settings, who, NAME) == "5 notes"
    assert await read_behind(app.state.sessionmaker, settings, who, NAME) == "nothing to do"
    page = await mira.page()
    assert MOVED["says"] in said(page)
    # That was ours, not hers.
    assert page["readings_left"] == DAILY_LIMITS["read_up"]


async def test_when_no_model_has_time_behind(
    mira: Someone, app: FastAPI, settings: Settings, net: respx.MockRouter,
    monkeypatch: pytest.MonkeyPatch, web: Sites,
) -> None:  # fmt: skip
    await _save(mira)
    net["models"].mock(return_value=BUSY)
    monkeypatch.setattr("landswell.employers.service.Outside", lambda: Outside(web))
    async with app.state.sessionmaker() as session:
        who = await session.scalar(select(Application.user_id))
    with pytest.raises(TaskError):
        await read_behind(app.state.sessionmaker, settings, who, NAME)


async def test_the_demo_and_its_employers(mira: Someone, app: FastAPI, settings: Settings) -> None:
    job = await mira.add_job()
    async with app.state.sessionmaker() as session:
        me = await session.scalar(select(Job.added_by).where(Job.id == job["id"]))
        session.add(Profile(user_id=DEMO_PERSON))
        await session.flush()
        await session.execute(update(Job).values(added_by=DEMO_PERSON))
        session.add(DemoVisitor(user_id=me, token_hash="made-up"))
        await session.commit()
    page = await mira.page()
    assert page["made_up"]
    assert code(await mira.ask("POST", f"{PATH}/read-up")) == (409, "made_up")
    await mira.done("PUT", f"/jobs/{job['id']}/saved")
    async with app.state.sessionmaker() as session:
        assert await session.scalar(select(func.count()).select_from(Task)) == 0
    assert (await mira.done("PUT", f"{PATH}/own", text="I like saunas."))["own_words"]


async def test_what_goes_with_an_account(mira: Someone, app: FastAPI) -> None:
    await mira.add_job()
    await mira.read_up()
    await mira.done("PUT", f"{PATH}/own", text="I like saunas.")
    [mine] = (await mira.done("GET", "/me/export"))["employer_sources"]
    assert (mine["plain_text"], mine["employer_notes"]) == ("I like saunas.", [])
    async with app.state.sessionmaker() as session:
        assert await session.scalar(select(func.count()).select_from(EmployerNote)) == 5
