"""Documents that people make besides a CV and letters: what stands on them, how they're named,
and which job they go along with."""

import io
import uuid
import zipfile
from collections.abc import Iterator
from typing import Any

import httpx
import pytest
import respx
from docx import Document
from fastapi import FastAPI
from pydantic import ValidationError
from sqlalchemy import delete, select, update

from landswell.attachments import asked as asking
from landswell.attachments.advice import Job, missing, sorted_out
from landswell.attachments.asked import letter_called
from landswell.attachments.kinds import Called, file_names, label
from landswell.attachments.pages import look_through
from landswell.cv.changes import key_of
from landswell.db.models import Application, Attachment, Profile, ProfileItem, Sheet
from landswell.db.models import Job as JobRow
from landswell.sheets.paper import Look, item_of, paper_of, says
from landswell.sheets.shapes import ChosenProject, Projects, Referee, References, Statement
from landswell.typeset.design import STYLES, Choices, StyleName
from landswell.typeset.fit import fit
from landswell.typeset.paper import Said, Sender, blocks_of
from landswell.typeset.plain import as_text
from landswell.typeset.word import as_word
from tests.agent_helpers import FERRIES, PIPELINES, set_up
from tests.conftest import TokenFactory, auth
from tests.cv_helpers import CLOUDFLARE, GROQ
from tests.letter_helpers import Letters, code
from tests.tailor_helpers import FEED, MAP, mira_parts

LOOK = Look(Sender("Mira Lind", "Tampere, Finland", "", "mira@example.com", ()), "", "en", None)
OUTI = {
    "name": "Outi Salmela",
    "role": "Engineering manager",
    "company": "Saunavuoro Oy",
    "knows": "Led the team I worked in from 2022 to 2025.",
    "email": "outi@example.com",
    "phone": "+358 40 123 4567",
}
PEOPLE = {"kind": "references", "people": [OUTI, {"name": "Pekka Ranta", "agreed": True}]}
PLAN = """\
Nobody knows how many people miss a bus.

Two questions lead the work:
- How often does it happen?
- What would help?"""
TEXT = {"kind": "statement", "parts": [{"text": "A plan."}, {"heading": "Why", "text": PLAN}]}


def _asked(ad: str) -> asking.Asked:
    return asking.asked_in("".join(f"<p>{line}</p>" for line in ad.split("\n")))


# What stands on them


def test_a_text_the_way_people_type_it() -> None:
    assert blocks_of(f"{PLAN}\n\n* More points\n\nAnd an end,\nin two lines.") == (
        Said(("Nobody knows how many people miss a bus.",)),
        Said(("Two questions lead the work:",)),
        Said(("How often does it happen?", "What would help?", "More points"), points=True),
        Said(("And an end,", "in two lines.")),
    )
    assert blocks_of("  \n\n") == ()


def test_people_on_a_list_of_references() -> None:
    paper = paper_of(References.model_validate(PEOPLE), None, [], LOOK)

    assert paper.title == "References"
    outi, pekka = paper.entries
    assert (outi.title, outi.place) == ("Outi Salmela", "Engineering manager, Saunavuoro Oy")
    assert outi.ways == (
        ("outi@example.com", "mailto:outi@example.com"),
        ("+358 40 123 4567", "tel:+358401234567"),
    )
    assert (pekka.place, pekka.said, pekka.ways) == ("", (), ())
    # Whether someone said yes is nobody else's business.
    assert "agreed" not in as_text(paper, Choices().design("en"))
    finnish = Look(LOOK.sender, "", "fi", None)
    assert paper_of(References(), None, [], finnish).title == "Suosittelijat"


def test_projects_say_what_the_profile_says() -> None:
    items = mira_parts().items
    bus = next(item for item in items if item.title == MAP.title)
    job = next(item for item in items if item.kind == "experience")
    chosen = Projects(
        chosen=[
            ChosenProject(
                key=key_of(bus), name=MAP.title, about="For people who wait.", tools=["React"],
                left_out=bus.highlights[:1],
            ),
            ChosenProject(key=key_of(job), name=job.title),
            ChosenProject(key="0" * 12, name="Long gone"),
        ]
    )  # fmt: skip

    paper = paper_of(chosen, "Selected projects", items, LOOK)

    first, second = paper.entries
    assert (paper.title, first.title, second.title) == ("Selected projects", MAP.title, job.title)
    assert first.said[0] == Said(("For people who wait.",))
    assert bus.highlights[0] not in str(first.said)
    assert first.names == ("Tools", ("React",))
    assert second.place == job.organization
    assert says(chosen, items) == "1 project, 1 job"
    # Another date on the profile gives it another key. The name still finds it.
    bus.start_date = "2019"
    assert item_of(chosen.chosen[0], items) is bus


def test_a_heading_waits_for_its_text() -> None:
    plan = Statement.model_validate({"parts": [*TEXT["parts"], {"heading": "Timetable"}]})

    paper = paper_of(plan, "Research plan", [], LOOK)

    assert [entry.title for entry in paper.entries] == ["", "Why"]


@pytest.mark.parametrize("style", STYLES)
async def test_every_style_has_all_of_it(style: StyleName) -> None:
    design = Choices(style=style).design("en")
    for content, said in (
        (References.model_validate(PEOPLE), ["Outi Salmela", "outi@example.com", "Pekka Ranta"]),
        (Statement.model_validate(TEXT), ["A plan.", "Why", "What would help?"]),
    ):
        paper = paper_of(content, "Notes on buses", [], LOOK)
        fitted = await fit(paper, design)
        read = look_through(fitted.printed.pdf).text
        assert all(each in read for each in ["Mira Lind", *said]), read
        word = Document(io.BytesIO(as_word(paper, design)))
        text = "\n".join(paragraph.text for paragraph in word.paragraphs)
        assert all(each in text for each in said), text


async def test_a_plan_may_take_several_pages() -> None:
    long = Statement.model_validate({"parts": [{"text": "\n\n".join([PLAN] * 30)}]})

    fitted = await fit(paper_of(long, "Research plan", [], LOOK), Choices().design("en"))

    assert fitted.printed.pages == 3


@pytest.mark.parametrize(
    "wrong",
    [
        {"name": ""},
        {"name": "Outi", "email": "outi at work"},
        {"name": "Outi", "phone": "ask me"},
    ],
)
def test_people_who_cannot_be_reached(wrong: dict[str, str]) -> None:
    with pytest.raises(ValidationError):
        Referee.model_validate(wrong)


# What they're called


def test_names_say_what_it_is() -> None:
    sheets = [
        Called("references"),
        Called("references", title="Academic references"),
        Called("projects"),
        Called("statement", title="Research plan", company="Kelohonka University Oy"),
        Called("statement", title="Research plan"),
    ]

    assert file_names("Mira Lind", sheets) == [
        "Mira-Lind-References",
        "Mira-Lind-Academic-References",
        "Mira-Lind-Projects",
        "Mira-Lind-Research-Plan-Kelohonka-University",
        "Mira-Lind-Research-Plan",
    ]
    assert label(sheets[3]) == "Research plan"
    assert label(Called("references"), "sv") == "Referenser"


@pytest.mark.parametrize(
    ("ad", "language", "name"),
    [
        ("Send your CV and a motivation letter.", "en", "motivation letter"),
        ("Attach a letter of motivation to your application.", "en", "motivation letter"),
        ("Lähetä motivaatiokirje ja CV.", "fi", "motivaatiokirje"),
        ("Send your CV and a cover letter.", "en", ""),
        ("Lähetä hakemuskirje ja CV.", "fi", ""),
        ("Send your CV.", "en", ""),
    ],
)
def test_a_letter_is_called_what_the_ad_calls_it(ad: str, language: Any, name: str) -> None:
    assert letter_called(_asked(ad), language) == name


# What ads want


@pytest.mark.parametrize(
    ("ad", "named"),
    [
        ("Attach your CV and a research plan (maximum five pages).", "Research plan"),
        ("Please enclose a list of publications with your application.", "List of publications"),
        ("Submit a teaching portfolio and your CV.", "Teaching portfolio"),
        ("Liitä hakemukseesi tutkimussuunnitelma.", "Tutkimussuunnitelma"),
        ("Bifoga en forskningsplan till din ansökan.", "Forskningsplan"),
    ],
)
def test_what_universities_want(ad: str, named: str) -> None:
    (ask,) = [each for each in _asked(ad).documents if each.what != "cv"]

    assert (ask.what, ask.named) == ("statement", named)


def _sheet(kind: str, title: str | None = None, **more: Any) -> Sheet:
    return Sheet(id=uuid.uuid4(), kind=kind, title=title, content={}, **more)


def test_a_length_belongs_to_what_it_stands_beside() -> None:
    asked = _asked("Send a motivation letter and a research plan of two pages at most.")
    assert {ask.what: ask.most_pages for ask in asked.documents} == {"letter": None, "statement": 2}


def test_which_ones_go_along() -> None:
    asked = _asked("Attach a research plan, references and a link to your portfolio.")
    sheets = [
        _sheet("statement", "Short bio"),
        _sheet("statement", "Research plan"),
        _sheet("references"),
        _sheet("projects", "Selected projects"),
    ]

    told = {said.paper.title: said for said in sorted_out(asked, Job(["FI"], "en"), sheets)}

    assert [title for title, said in told.items() if said.suggested] == [
        "Research plan", "Selected projects", None,
    ]  # fmt: skip
    assert told["Short bio"].why == "The ad asks for a research plan. Send this if it is one."
    without = sorted_out(_asked("Send your CV."), Job(["FI"], "en"), sheets)
    assert not any(said.suggested for said in without)
    # A real sample is more than a sheet that says what one could look at.
    sample = Attachment(kind="work_sample", title="Bus map")
    told = sorted_out(asked, Job(["FI"], "en"), [*sheets, sample])
    assert {said.paper.title for said in told if said.suggested} >= {"Bus map"}
    assert "Selected projects" not in {said.paper.title for said in told if said.suggested}
    # What they made for this job goes along, whatever the ad says.
    (made,) = sorted_out(
        _asked("Send your CV."),
        Job(["FI"], "en"),
        [_sheet("statement", "Why saunas", application_id=uuid.uuid4())],
    )
    assert (made.suggested, made.why) == (True, "You made it for this job.")


def test_what_is_still_missing() -> None:
    asked = _asked("Attach a research plan and references to your application.")

    def wanted(*sheets: Sheet) -> list[str]:
        found = missing(asked, sheets, in_finland=True, links=[], headings=[])
        return [each.named for each in found]

    assert wanted() == ["References", "Research plan"]
    assert wanted(_sheet("references"), _sheet("statement", "Short bio")) == ["Research plan"]
    assert wanted(_sheet("references"), _sheet("statement", "My research plan")) == []


# In the API


class Sheets(Letters):
    jobs: dict[Any, int]
    applications: dict[str, str]

    async def make(self, kind: str, **body: Any) -> Any:
        response = await self.ask("POST", "/sheets", kind=kind, **body)
        assert response.status_code == 201, response.text
        return response.json()

    async def save(self, sheet: Any, content: Any, title: str | None = None) -> Any:
        return await self.done("PUT", f"/sheets/{sheet['id']}", title=title, content=content)

    async def listed(self) -> Any:
        return (await self.done("GET", "/sheets"))["items"]

    async def parts(self, title: str) -> dict[str, Any]:
        pack = await self.done("GET", f"/applications/{self.applications[title]}/pack")
        return {part["label"]: part for part in pack["parts"]}


DATA_JOB, FERRY_JOB = PIPELINES.title, FERRIES.title


@pytest.fixture
def user_id() -> uuid.UUID:
    return uuid.uuid4()


@pytest.fixture
def models() -> Iterator[None]:
    with respx.mock:
        respx.post(CLOUDFLARE).mock(return_value=httpx.Response(500))
        respx.post(GROQ).mock(return_value=httpx.Response(500))
        yield


@pytest.fixture
async def mine(
    app: FastAPI,
    client: httpx.AsyncClient,
    make_token: TokenFactory,
    db: None,
    models: None,
    user_id: uuid.UUID,
) -> Sheets:
    openings = (PIPELINES, FERRIES)
    ids = await set_up(app, user_id, *openings)
    mine = Sheets(client, auth(make_token(user_id=user_id)))
    mine.applications = {
        opening.title: (await mine.done("PUT", f"/jobs/{ids[opening]}/saved"))["id"]
        for opening in openings
    }
    return mine


@pytest.mark.db
async def test_a_list_of_references(mine: Sheets) -> None:
    sheet = await mine.make("references")
    assert (sheet["label"], sheet["says"], sheet["is_empty"]) == ("References", "No people", True)

    sheet = await mine.save(sheet, PEOPLE)

    assert (sheet["says"], sheet["is_empty"]) == ("2 people", False)
    assert sheet["name"] == "Test-Person-References"
    assert sheet["content"]["people"][0]["agreed"] is False
    pdf = await mine.ask("GET", f"/sheets/{sheet['id']}/file/pdf")
    assert "Test-Person-References.pdf" in pdf.headers["content-disposition"]
    assert "outi@example.com" in look_through(pdf.content).text
    word = await mine.ask("GET", f"/sheets/{sheet['id']}/file/word")
    assert "Outi Salmela" in "\n".join(
        paragraph.text for paragraph in Document(io.BytesIO(word.content)).paragraphs
    )
    shown = await mine.done("GET", f"/sheets/{sheet['id']}/pages")
    assert (len(shown["pages"]), shown["left_out"]) == (1, [])

    assert (await mine.ask("DELETE", f"/sheets/{sheet['id']}")).status_code == 204
    assert await mine.listed() == []
    assert code(await mine.ask("GET", f"/sheets/{sheet['id']}")) == (404, "not_found")


@pytest.mark.db
async def test_projects_to_begin_with(mine: Sheets, app: FastAPI, user_id: uuid.UUID) -> None:
    assert (await mine.make("projects"))["content"]["chosen"] == []
    async with app.state.sessionmaker() as session:
        for position, title in enumerate((MAP.title, FEED.title), start=20):
            session.add(
                ProfileItem(
                    user_id=user_id, kind="project", title=title, position=position,
                    highlights=["Built with React and Leaflet."], on_cv=False,
                )
            )  # fmt: skip
        await session.commit()

    sheet = await mine.make("projects", title="Selected projects")

    # Whether it's on the CV doesn't matter here.
    assert [each["name"] for each in sheet["content"]["chosen"]] == [MAP.title, FEED.title]
    assert sheet["content"]["chosen"][0]["tools"] == ["React", "Leaflet"]
    assert [each["kind"] for each in sheet["to_pick"]][:3] == ["project", "project", "experience"]
    assert (sheet["name"], sheet["says"]) == ("Test-Person-Selected-Projects", "2 projects")


@pytest.mark.db
async def test_a_text_for_one_job(mine: Sheets, app: FastAPI) -> None:
    assert (await mine.ask("POST", "/sheets", kind="statement")).status_code == 422

    sheet = await mine.make(
        "statement", title="Research plan", application=mine.applications[DATA_JOB]
    )
    part = (await mine.parts(DATA_JOB))["Research plan"]
    assert (part["ready"], part["why"]) == (False, "There's nothing in it yet.")
    sheet = await mine.save(sheet, TEXT, "Research plan")

    assert sheet["made_for"]["job"] == DATA_JOB
    company = sheet["made_for"]["company"]
    assert sheet["name"] == f"Test-Person-Research-Plan-{company.replace(' ', '-')}"
    part = (await mine.parts(DATA_JOB))["Research plan"]
    assert (part["chosen"], part["why"], part["sheet"]) == (
        True, "You made it for this job.", "statement",
    )  # fmt: skip
    # Nobody else gets to read what was written for this employer.
    assert "Research plan" not in await mine.parts(FERRY_JOB)
    assert code(await mine.ask("PUT", f"/sheets/{sheet['id']}", title="x", content=PEOPLE)) == (
        422, "another_kind",
    )  # fmt: skip

    files = await mine.ask("GET", f"/applications/{mine.applications[DATA_JOB]}/pack/zip")
    names = zipfile.ZipFile(io.BytesIO(files.content)).namelist()
    assert f"{sheet['name']}.pdf" in names
    async with app.state.sessionmaker() as session:
        await session.execute(
            delete(Application).where(Application.id == uuid.UUID(mine.applications[DATA_JOB]))
        )
        await session.commit()
    # The text stays when the job goes, and it's still not for anyone else.
    (kept,) = await mine.listed()
    assert kept["made_for"] == {"application": None, "job": None, "company": company}
    assert "Research plan" not in await mine.parts(FERRY_JOB)


@pytest.mark.db
async def test_what_is_made_for_a_job_goes_along_with_what_they_picked(mine: Sheets) -> None:
    where = f"/applications/{mine.applications[DATA_JOB]}/pack"
    await mine.done("PUT", where, letter=True, cv=True, attachments=[])

    made_for = mine.applications[DATA_JOB]
    await mine.save(
        await mine.make("statement", title="Short bio", application=made_for), TEXT, "Short bio"
    )

    assert (await mine.parts(DATA_JOB))["Short bio"]["chosen"]


@pytest.mark.db
async def test_texts_begin_with_their_usual_headings(mine: Sheets) -> None:
    starts = (await mine.done("GET", "/sheets"))["starts"]
    headings = {start["title"]: start["headings"] for start in starts}
    assert headings["Research plan"][0] == "Background"
    assert headings["Short bio"] == []


@pytest.mark.db
async def test_references_in_the_pack(mine: Sheets, app: FastAPI) -> None:
    async with app.state.sessionmaker() as session:
        ad = "<p>Send your CV, a motivation letter and references.</p>"
        await session.execute(update(JobRow).values(description_html=ad))
        await session.commit()
    where = f"/applications/{mine.applications[DATA_JOB]}/pack"
    (gap,) = (await mine.done("GET", where))["missing"]
    assert (gap["what"], gap["named"]) == ("reference", "References")

    await mine.save(await mine.make("references"), PEOPLE)

    pack = await mine.done("GET", where)
    assert pack["missing"] == []
    parts = {part["label"]: part for part in pack["parts"]}
    assert "Motivation letter" in parts
    assert (parts["References"]["chosen"], parts["References"]["why"]) == (
        True, "The ad asks for it.",
    )  # fmt: skip
    assert "Ask Outi Salmela before you send your list of references." in pack["notes"]
    # They can leave it out all the same.
    await mine.done("PUT", where, letter=True, cv=True, attachments=[])
    assert not (await mine.parts(DATA_JOB))["References"]["chosen"]


@pytest.mark.db
async def test_only_so_many(
    mine: Sheets, app: FastAPI, user_id: uuid.UUID, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("landswell.sheets.store.MOST_SHEETS", 1)
    await mine.make("references")

    assert code(await mine.ask("POST", "/sheets", kind="projects")) == (409, "too_many_documents")


@pytest.mark.db
async def test_nobody_sees_those_of_someone_else(
    mine: Sheets, app: FastAPI, client: httpx.AsyncClient, make_token: TokenFactory
) -> None:
    sheet = await mine.make("references", content=PEOPLE)
    stranger = Sheets(client, auth(make_token(user_id=uuid.uuid4())))

    for method, path in (("GET", ""), ("DELETE", ""), ("GET", "/pages"), ("GET", "/file/pdf")):
        response = await stranger.ask(method, f"/sheets/{sheet['id']}{path}")
        assert code(response) == (404, "not_found")
    # Nor can they make one for somebody else's job.
    body = {"kind": "references", "application": mine.applications[DATA_JOB]}
    assert code(await stranger.ask("POST", "/sheets", **body)) == (404, "not_found")


@pytest.mark.db
async def test_they_go_with_the_account(mine: Sheets, app: FastAPI, user_id: uuid.UUID) -> None:
    await mine.make("references", content=PEOPLE)
    exported = await mine.ask("GET", "/me/export")
    assert "Outi Salmela" in exported.text

    async with app.state.sessionmaker() as session:
        await session.execute(delete(Profile).where(Profile.user_id == user_id))
        await session.commit()
        assert await session.scalar(select(Sheet.id)) is None
