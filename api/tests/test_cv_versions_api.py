"""Several versions of a CV in the API: what a job's CV begins from, and what happens when a
version changes."""

import uuid
from collections.abc import Iterator
from io import BytesIO
from typing import Any

import httpx
import pytest
import respx
from docx import Document
from fastapi import FastAPI
from sqlalchemy import delete, select, update

from landswell.cv import versions
from landswell.db.models import ApplicationCv, CvVersion, Profile, ProfileItem
from tests.agent_helpers import FERRIES, PIPELINES, SAUNAS, set_up
from tests.conftest import TokenFactory, auth
from tests.cv_helpers import CLOUDFLARE, GROQ
from tests.letter_helpers import BUSY, Letters, code
from tests.tailor_helpers import tailored

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("db")]

LINE, MODELS = "Built pipelines in Python and Spark", "Wrote dbt models"
FOR_DATA = "Data engineer for calm pipelines"
DATA = {"name": "Data jobs", "roles": ["data_engineering", "analytics"]}


class Versions(Letters):
    """Someone's versions, and the CVs for a data job and a backend job they've saved."""

    applications: dict[str, str]

    async def of(self, title: str, method: str = "GET", path: str = "", **body: Any) -> Any:
        return await self.done(method, f"/applications/{self.applications[title]}/cv{path}", **body)

    async def add(self, **body: Any) -> Any:
        response = await self.ask("POST", "/cv-versions", **(DATA | body))
        assert response.status_code == 201, response.text
        return response.json()

    async def change(self, version: Any, path: str = "", method: str = "PUT", **body: Any) -> Any:
        return await self.done(method, f"/cv-versions/{version['id']}{path}", **body)

    async def listed(self, title: str) -> Any:
        """What the board says about the application."""
        every = (await self.done("GET", "/applications"))["items"]
        return next(each for each in every if each["id"] == self.applications[title])

    async def reword(self, version: Any, text: str, kind: str = "headline", line: str = "") -> Any:
        return await self.change(version, "/wording", kind=kind, line=line, text=text)

    async def move(self, title: str, stage: str) -> Any:
        return await self.done("PATCH", f"/applications/{self.applications[title]}", stage=stage)


@pytest.fixture
def user_id() -> uuid.UUID:
    return uuid.uuid4()


@pytest.fixture(autouse=True)
def models() -> Iterator[None]:
    with respx.mock:
        respx.post(CLOUDFLARE).mock(return_value=BUSY)
        respx.post(GROQ).mock(return_value=tailored("", [], {}))
        yield


@pytest.fixture
async def mine(
    app: FastAPI, client: httpx.AsyncClient, make_token: TokenFactory, user_id: uuid.UUID
) -> Versions:
    openings = (PIPELINES, FERRIES, SAUNAS)
    ids = await set_up(app, user_id, *openings)
    mine = Versions(client, auth(make_token(user_id=user_id)))
    mine.applications = {
        opening.title: (await mine.done("PUT", f"/jobs/{ids[opening]}/saved"))["id"]
        for opening in openings[:2]
    }
    return mine


def headline(page: Any) -> str:
    return page["cv"]["headline"]["text"]


def begins_from(cv: Any) -> Any:
    names = {each["id"]: each["name"] for each in cv["start"]["versions"]}
    return names.get(cv["start"]["version"])


def lines(page: Any) -> list[str]:
    entries = [entry for section in page["cv"]["sections"] for entry in section["entries"]]
    return [line["text"] for entry in entries for line in entry["lines"]]


async def test_a_saved_job_begins_from_the_version_for_it(mine: Versions) -> None:
    before = await mine.of("Data Engineer")
    assert before["start"] == {
        "version": None, "fitting": None, "versions": [], "roles": ["data_engineering"],
    }  # fmt: skip

    version = await mine.add()
    assert (version["changed"], version["used_by"]) == (0, 1)
    version = await mine.reword(version, FOR_DATA)
    version = await mine.reword(version, "", "line", MODELS)
    version = await mine.change(version, "/skills", names=["SQL", "python", "Python", "dbt"])
    assert (version["changed"], version["cv"]["skills"]) == (3, ["SQL", "python", "dbt"])

    data = await mine.of("Data Engineer")
    assert (begins_from(data), headline(data), lines(data)) == ("Data jobs", FOR_DATA, [LINE])
    assert (data["status"], data["changes"]) == ("none", [])
    other = await mine.of("Backend Developer")
    assert (begins_from(other), headline(other)) == (None, "Data engineer")
    assert [each["name"] for each in other["start"]["versions"]] == ["Data jobs"]
    # Looking doesn't make it an application they've begun.
    listed = await mine.listed("Data Engineer")
    assert not listed["started"] and listed["cv"] is None

    # It goes out like this, too.
    for path in (
        f"/applications/{mine.applications['Data Engineer']}/cv/word",
        f"/cv-versions/{version['id']}/word",
    ):
        response = await mine.ask("GET", path)
        said = [paragraph.text for paragraph in Document(BytesIO(response.content)).paragraphs]
        assert FOR_DATA in said and MODELS not in said
    read = await mine.done("POST", "/design/reading", show="cv", version=version["id"])
    assert FOR_DATA in read["text"]
    length = await mine.done("GET", f"/cv-versions/{version['id']}/length")
    assert length["pages"] == 1


async def test_changes_for_a_job_go_on_top(mine: Versions) -> None:
    version = await mine.reword(await mine.add(), FOR_DATA)
    version = await mine.reword(version, "Built pipelines in Python", "line", LINE)
    cv = await mine.of(
        "Data Engineer", "PUT", "/wording", kind="line", line="Built pipelines in Python",
        text="Built the pipelines in Python",
    )  # fmt: skip
    assert (begins_from(cv), cv["accepted"]) == ("Data jobs", 1)
    assert lines(cv)[0] == "Built the pipelines in Python"
    # What a line said before is what the version makes of it.
    assert cv["changes"][0]["before"] == ["Built pipelines in Python"]

    # The version knows nothing of it, and what changes there comes through.
    assert lines(await mine.change(version, method="GET"))[0] == "Built pipelines in Python"
    await mine.reword(version, "Data engineer")
    cv = await mine.of("Data Engineer")
    assert (headline(cv), lines(cv)[0]) == ("Data engineer", "Built the pipelines in Python")

    cv = await mine.of("Data Engineer", "PUT", "/skills", names=["dbt", "SQL"])
    assert (cv["cv"]["skills"], cv["accepted"]) == (["dbt", "SQL"], 2)
    cv = await mine.of("Data Engineer", "DELETE")
    assert (cv["changes"], begins_from(cv), cv["status"]) == ([], "Data jobs", "none")


async def test_suggestions_go_on_top_too(mine: Versions) -> None:
    version = await mine.change(await mine.add(), "/skills", names=["dbt", "SQL", "Python"])
    done = (await mine.states(f"/applications/{mine.applications['Data Engineer']}/cv"))[-1]
    assert (done["status"], begins_from(done)) == ("ready", "Data jobs")
    [order] = [change for change in done["changes"] if change["kind"] == "skills"]
    assert order["before"] == version["cv"]["skills"]
    assert (await mine.listed("Data Engineer"))["cv"]["state"] == "open"


async def test_changes_stay_with_their_line(mine: Versions) -> None:
    """Whether another version is picked, or a version changes."""
    warm, warmer = "Built the pipelines in Python", "Built the pipelines that run at night"
    version = await mine.reword(await mine.add(), "Built pipelines in Python", "line", LINE)
    await mine.of(
        "Data Engineer", "PUT", "/wording", kind="line", line=lines(version)[0], text=warm
    )
    for start, before in ((None, LINE), (version["id"], lines(version)[0])):
        cv = await mine.of("Data Engineer", "PUT", "/start", version=start)
        assert (lines(cv)[0], cv["changes"][0]["before"], cv["accepted"]) == (warm, [before], 1)

    await mine.reword(version, warmer, "line", LINE)
    cv = await mine.of("Data Engineer")
    assert (lines(cv)[0], cv["changes"][0]["before"]) == (warm, [warmer])
    path = f"/changes/{cv['changes'][0]['id']}"
    assert lines(await mine.of("Data Engineer", "PUT", path, state="skipped"))[0] == warmer


async def test_picking_where_it_begins(app: FastAPI, mine: Versions) -> None:
    data = await mine.reword(await mine.add(), FOR_DATA)
    other = await mine.add(name="Backend", roles=["backend"])

    cv = await mine.of("Data Engineer", "PUT", "/start", version=None)
    assert (begins_from(cv), headline(cv)) == (None, "Data engineer")
    assert cv["start"]["fitting"] == data["id"]
    # That's a choice, and starting over doesn't undo it.
    await mine.of("Data Engineer", "PUT", "/wording", kind="headline", line="", text="Something")
    assert begins_from(await mine.of("Data Engineer", "DELETE")) is None
    cv = await mine.of("Data Engineer", "PUT", "/start", version=other["id"])
    assert begins_from(cv) == "Backend"
    listed = (await mine.done("GET", "/cv-versions"))["items"]
    used = {each["name"]: each["used_by"] for each in listed}
    assert used == {"Backend": 2, "Data jobs": 0}

    # Back where it was by itself, nothing is left of it.
    cv = await mine.of("Data Engineer", "PUT", "/start", version=data["id"])
    assert (begins_from(cv), cv["status"]) == ("Data jobs", "none")
    async with app.state.sessionmaker() as session:
        assert not (await session.scalars(select(ApplicationCv))).all()

    path = f"/applications/{mine.applications['Data Engineer']}/cv/start"
    assert code(await mine.ask("PUT", path, version=str(uuid.uuid4()))) == (404, "not_found")


async def test_what_went_out_stays_with_what_it_began_from(mine: Versions) -> None:
    await mine.move("Backend Developer", "applied")
    await mine.reword(await mine.add(name="Backend", roles=["backend"]), "Backend developer")
    # There was no such version when they applied.
    assert begins_from(await mine.of("Backend Developer")) is None

    await mine.reword(await mine.add(), FOR_DATA)
    await mine.move("Data Engineer", "applied")
    await mine.add(name="Pipelines", roles=["data_engineering"])
    cv = await mine.of("Data Engineer")
    assert (begins_from(cv), headline(cv)) == ("Data jobs", FOR_DATA)
    assert cv["status"] == "ready"
    assert (await mine.listed("Data Engineer"))["cv"] is None


async def test_keeping_a_cv_as_a_version(mine: Versions) -> None:
    first = await mine.reword(await mine.add(), FOR_DATA)
    await mine.reword(first, "", "line", MODELS)
    summary = "Six years of pipelines."
    await mine.of("Data Engineer", "PUT", "/wording", kind="summary", line="", text=summary)
    cv = await mine.of("Data Engineer", "PUT", "/skills", names=["SQL", "dbt"])

    application = mine.applications["Data Engineer"]
    kept = await mine.add(name="Banks", roles=[], application=application)
    assert kept["cv"]["skills"] == cv["cv"]["skills"] == ["SQL", "dbt"]
    assert (headline(kept), kept["cv"]["summary"]["text"]) == (FOR_DATA, summary)
    # The line that the version does without is still there to put back.
    assert lines(kept) == [LINE, ""] and lines(cv) == [LINE]
    assert (kept["changed"], kept["used_by"]) == (4, 0)
    assert all(change["by_hand"] and not change["why"] for change in kept["changes"])
    # The one for the job goes on as it was.
    assert begins_from(await mine.of("Data Engineer")) == "Data jobs"

    updated = await mine.change(first, f"/like/{application}")
    assert (headline(updated), updated["cv"]["summary"]["text"]) == (FOR_DATA, summary)
    cv = await mine.of("Data Engineer")
    assert (cv["cv"]["summary"]["text"], cv["cv"]["skills"]) == (summary, ["SQL", "dbt"])
    # Nothing on it is for this job alone any more.
    assert (cv["accepted"], cv["changes"]) == (0, [])
    pack = await mine.done("GET", f"/applications/{application}/pack")
    [why] = [part["why"] for part in pack["parts"] if part["key"] == "cv"]
    assert why == "It's what Data jobs says, a version of your CV that you keep."


async def test_a_version_for_jobs_like_these(
    mine: Versions, monkeypatch: pytest.MonkeyPatch
) -> None:
    """What the open jobs of its kind ask for most goes first."""
    none = await mine.add(name="Without jobs")
    assert none["changed"] == 0
    assert code(await mine.ask("POST", f"/cv-versions/{none['id']}/sort")) == (409, "too_few_jobs")

    monkeypatch.setattr(versions, "ENOUGH_JOBS", 2)
    backend = await mine.add(name="Backend", roles=["backend"])
    assert backend["cv"]["skills"][:2] == ["Python", "Docker"]
    [order] = backend["changes"]
    assert (order["kind"], order["state"], order["by_hand"]) == ("skills", "accepted", False)
    # Undone, and sorted again.
    undone = await mine.change(backend, f"/changes/{order['id']}", state="skipped")
    assert (undone["changed"], undone["cv"]["skills"][0]) == (0, "Python")
    again = await mine.change(backend, "/sort", "POST")
    assert again["cv"]["skills"] == backend["cv"]["skills"]
    # An order of their own stays.
    await mine.change(backend, "/skills", names=["SQL"])
    assert (await mine.change(backend, "/sort", "POST"))["cv"]["skills"] == ["SQL"]


async def test_names_and_room(mine: Versions, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(versions, "MOST_VERSIONS", 2)
    data = await mine.add()
    assert code(await mine.ask("POST", "/cv-versions", name="data JOBS")) == (409, "name_taken")
    other = await mine.add(name="Another")
    assert code(await mine.ask("POST", "/cv-versions", name="C")) == (409, "too_many_versions")
    path = f"/cv-versions/{other['id']}"
    assert code(await mine.ask("PUT", path, name="Data jobs")) == (409, "name_taken")
    assert (await mine.ask("PUT", path, name="Other", roles=["no such work"])).status_code == 422

    renamed = await mine.change(data, name="DATA JOBS", roles=["backend"])
    assert (renamed["name"], renamed["roles"], renamed["used_by"]) == ("DATA JOBS", ["backend"], 1)
    listed = await mine.done("GET", "/cv-versions")
    assert [each["name"] for each in listed["items"]] == ["Another", "DATA JOBS"]
    # What they look for comes first.
    assert listed["work"][0] == {"value": "data_engineering", "label": "Data engineering"}


async def test_a_deleted_version(mine: Versions) -> None:
    version = await mine.reword(await mine.add(), FOR_DATA)
    await mine.of("Data Engineer", "PUT", "/wording", kind="summary", line="", text="Hello.")
    await mine.of("Data Engineer", "PUT", "/skills", names=["SQL"])
    await mine.move("Backend Developer", "applied")
    await mine.of("Backend Developer", "PUT", "/start", version=version["id"])
    assert (await mine.ask("DELETE", f"/cv-versions/{version['id']}")).status_code == 204
    # What was worked on or sent still says the same.
    cv = await mine.of("Data Engineer")
    assert (begins_from(cv), headline(cv), cv["accepted"]) == (None, FOR_DATA, 3)
    assert (cv["cv"]["summary"]["text"], cv["cv"]["skills"]) == ("Hello.", ["SQL"])
    sent = await mine.of("Backend Developer")
    assert (begins_from(sent), headline(sent), sent["accepted"]) == (None, FOR_DATA, 1)
    # It's for this job alone now, and can be undone here.
    path = f"/changes/{sent['changes'][0]['id']}"
    assert headline(await mine.of("Backend Developer", "PUT", path, state="skipped")) != FOR_DATA
    assert code(await mine.ask("GET", f"/cv-versions/{version['id']}")) == (404, "not_found")


async def test_leaving_things_out_of_a_version(app: FastAPI, mine: Versions) -> None:
    version = await mine.add()
    entry = version["cv"]["sections"][0]["entries"][1]
    version = await mine.change(version, f"/entries/{entry['key']}", left_out=True)
    assert version["changes"][0]["kind"] == "left_out"
    data = await mine.of("Data Engineer")
    assert lines(data) == [LINE]
    # It's there to put on this one all the same.
    assert [each["name"] for each in data["cv"]["not_on_it"]] == ["Junior Data Engineer"]
    data = await mine.of("Data Engineer", "PUT", f"/entries/{entry['key']}", left_out=False)
    assert MODELS in lines(data)

    # A date that someone corrects on the profile doesn't bring it back.
    async with app.state.sessionmaker() as session:
        later = ProfileItem.title == "Junior Data Engineer"
        await session.execute(update(ProfileItem).where(later).values(start_date="2021-03"))
        await session.commit()
    version = await mine.change(version, method="GET")
    [gone] = [each for each in version["cv"]["sections"][0]["entries"] if each["left_out"]]
    assert gone["title"] == "Junior Data Engineer"
    version = await mine.change(version, f"/entries/{gone['key']}", left_out=False)
    assert version["changed"] == 0
    missing = f"/cv-versions/{version['id']}/entries/nothing"
    assert code(await mine.ask("PUT", missing, left_out=True)) == (409, "changed")


async def test_versions_are_private(
    app: FastAPI, mine: Versions, client: httpx.AsyncClient, make_token: TokenFactory
) -> None:
    version = await mine.add()
    other = Versions(client, auth(make_token(user_id=uuid.uuid4())))
    path = f"/cv-versions/{version['id']}"
    for method, more, body in (
        ("GET", "", {}), ("PUT", "", DATA), ("DELETE", "", {}), ("GET", "/pdf", {}),
        ("PUT", "/skills", {"names": []}), ("POST", "/sort", {}), ("GET", "/length", {}),
    ):  # fmt: skip
        assert code(await other.ask(method, path + more, **body)) == (404, "not_found")
    assert (await other.done("GET", "/cv-versions"))["items"] == []
    reading = await other.ask("POST", "/design/reading", show="cv", version=version["id"])
    assert code(reading) == (404, "not_found")
    async with app.state.sessionmaker() as session:
        await session.execute(delete(Profile))
        await session.commit()
        assert not (await session.scalars(select(CvVersion))).all()
