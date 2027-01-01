"""What letters, answers, interviews and the agent do with the notes about an employer."""

import json
import uuid
from collections.abc import Iterator
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
import respx
from fastapi import FastAPI

from landswell.agent.answer import check_answer
from landswell.agent.desk import Desk
from landswell.agent.steps import Step
from landswell.agent.tools import tools_for
from landswell.core.outside import Outside
from landswell.db.models import Employer, EmployerNote, EmployerSource
from landswell.employers import register, search
from landswell.employers.choose import MOST_NOTES, chosen
from landswell.employers.names import key_for
from landswell.employers.store import Known, KnownNote
from landswell.interviews.asking import questions_for_them
from landswell.interviews.topics import likely_questions, outline_of
from landswell.letters.claims import check_claims
from landswell.letters.instructions import for_an_answer, letter_shape
from landswell.letters.sources import with_notes
from landswell.llm.grounding import Line
from landswell.voice.voice import Voice
from tests.agent_helpers import FERRIES, PIPELINES, Opening, call, desk_of, set_up
from tests.conftest import TokenFactory, auth
from tests.cv_helpers import CLOUDFLARE, GROQ, model_reply
from tests.letter_helpers import AD, BUSY, Letters, draft, grounds
from tests.tailor_helpers import sides
from tests.web_helpers import Sites

SITE = EmployerSource(id=uuid.uuid4(), kind="site", url="https://www.tulva.example/about")
WIKI = EmployerSource(id=uuid.uuid4(), kind="wikipedia", url="https://en.wikipedia.org/wiki/T")
REGISTER = EmployerSource(id=uuid.uuid4(), kind="register", url="https://register.example/1")


def note(
    about: str, says: str, quote: str | None = None, source: EmployerSource = SITE,
    *, struck: bool = False,
) -> KnownNote:  # fmt: skip
    return KnownNote(
        EmployerNote(id=uuid.uuid4(), about=about, says=says, quote=quote), source, struck
    )


PAIRS = note("ways", "They pair on everything that touches money.", "We pair on all money code")
KIOSKS = note("does", "They build the terminals of 300 kiosks.", "our terminals in 300 kiosks")
MOVED = note("news", "They moved to Kubernetes in March 2026.", "In March 2026 we moved")
SINCE = note("numbers", "They've been registered in Espoo since 2014.", source=REGISTER)


def known(*notes: KnownNote, own: str = "", **more: Any) -> Known:
    sources = [EmployerSource(kind="own", plain_text=own, user_id=uuid.uuid4())] if own else []
    return Known("tulva-payments", "Tulva Payments Oy", None, tuple(sources), notes, **more)


def test_each_line_says_where_it_is_from() -> None:
    lines = known(KIOSKS, SINCE, own="I met two of them at a fair.\nThe pay is 5,000 euros.").lines
    assert list(map(str, lines)) == [
        "Your own notes: I met two of them at a fair.",
        "From tulva.example: They build the terminals of 300 kiosks.",
    ]


def test_a_note_that_was_crossed_out_is_gone() -> None:
    crossed = replace(KIOSKS, struck=True)
    assert known(crossed, PAIRS).lines == (Line(PAIRS.note.says, "From tulva.example"),)
    assert not any("300" in line.text for line in known(crossed, PAIRS).backing)


def test_a_few_notes_go_to_a_model() -> None:
    again = note("does", "They run card payments for banks and fintechs in 16 countries.")
    worth = note("numbers", "Their turnover was 12 million euros in 2025.")
    many = [note("tech", f"They write {name} for a living.") for name in ("Go", "Rust", "Elm")]
    own = "They look for someone for a team in Oulu."
    picked = [line.text for line in chosen(known(MOVED, *many, KIOSKS, again, worth, own=own), AD)]
    assert picked[0] == own
    assert KIOSKS.note.says in picked
    # The ad says this itself, and nobody wants to read their own turnover.
    assert again.note.says not in picked and worth.note.says not in picked
    assert sum("for a living" in each for each in picked) <= 2
    assert len(picked) == 1 + MOST_NOTES


def test_a_sentence_about_them_rests_on_a_note() -> None:
    plain = grounds()
    informed = with_notes(plain, known(KIOSKS, PAIRS))
    said = "You build the terminals of 300 kiosks."
    assert check_claims(said, plain).doubts
    found = check_claims(said, informed)
    assert found.doubts == ()
    assert Line(KIOSKS.note.says, "From tulva.example") in found.ad
    # The words on the page count as well.
    assert check_claims("You pair on all your money code.", informed).doubts == ()
    # A note about them says nothing about the person.
    assert check_claims("I've built terminals for 300 kiosks.", informed).doubts
    [doubt] = check_claims("You build the software of 40 harbours.", informed).doubts
    assert doubt.startswith("Neither the ad nor a note mentions")


def test_what_someone_wrote_about_themselves_counts_for_them() -> None:
    informed = with_notes(grounds(), known(own="I met two of your engineers at Junction."))
    assert check_claims("I met two of your engineers at Junction.", informed).doubts == ()
    others = with_notes(grounds(), known(own="They heat 40 swimming pools."))
    assert check_claims("I've heated 40 swimming pools.", others).doubts


def test_the_instructions_only_talk_of_notes_when_there_are_some() -> None:
    shape = letter_shape(opens="them", gap=True, may_confess=False)
    assert "ABOUT THEM" not in shape
    assert "ABOUT THEM" in letter_shape(opens="them", gap=True, may_confess=False, known=True)
    assert "ABOUT THEM" not in for_an_answer(Voice(), 80)
    assert "ABOUT THEM" in (told := for_an_answer(Voice(), 80, known=True)) and "{" not in told


def test_a_question_for_them_about_what_is_new() -> None:
    both = sides()
    assert all(each.about != "news" for each in questions_for_them(both))
    both = replace(sides(), employer=known(PAIRS, MOVED))
    [asked] = [each for each in questions_for_them(both) if each.about == "news"]
    assert asked.question == (
        "I read that you moved to Kubernetes in March 2026. What does that mean for this team?"
    )
    [motive] = [each for each in likely_questions(both) if each.topic == "motive"]
    points = [point for point in outline_of(motive, both) if point.label.startswith("What else")]
    assert {point.where for point in points} == {"From tulva.example"}


# With a database

database = [pytest.mark.db, pytest.mark.usefixtures("db")]
FIRST = "You build the terminals of 300 kiosks, and a wrong number there costs money."


@pytest.fixture
def net() -> Iterator[respx.MockRouter]:
    with respx.mock(assert_all_called=False) as net:
        net.post(GROQ, name="groq").mock(return_value=BUSY)
        net.post(CLOUDFLARE, name="cloudflare").mock(return_value=BUSY)
        net.get(register.ADDRESS).respond(json={"companies": []})
        net.get(url__regex=r"https://\w+\.wikipedia\.org/.*").respond(json={})
        net.post(search.ADDRESS, name="search").respond(json={"results": []})
        yield net


@pytest.fixture
def user_id() -> uuid.UUID:
    return uuid.uuid4()


@pytest.fixture
async def ids(app: FastAPI, user_id: uuid.UUID, db: None) -> dict[Opening, int]:
    return await set_up(app, user_id, PIPELINES, FERRIES)


async def knows(app: FastAPI, *notes: KnownNote, name: str = "acme", days_ago: int = 1) -> None:
    """Someone has read up on them already."""
    async with app.state.sessionmaker() as session:
        read_at = datetime.now(UTC) - timedelta(days=days_ago)
        session.add(Employer(key=key_for(name), name=name, read_at=read_at))
        await session.flush()
        source = EmployerSource(employer_key=key_for(name), kind="site", url="https://acme.example")
        session.add(source)
        await session.flush()
        for each in notes:
            row = EmployerNote(
                source_id=source.id, about=each.note.about, says=each.note.says,
                quote=each.note.quote, position=0,
            )  # fmt: skip
            session.add(row)
        await session.commit()


@pytest.mark.db
async def test_a_letter_that_knows_them(
    app: FastAPI, client: httpx.AsyncClient, make_token: TokenFactory, user_id: uuid.UUID,
    ids: dict[Opening, int], net: respx.MockRouter,
) -> None:  # fmt: skip
    await knows(app, KIOSKS)
    letters = Letters(client, auth(make_token(user_id=user_id)))
    saved = await letters.done("PUT", f"/jobs/{ids[PIPELINES]}/saved")
    letters.application = saved["id"]
    net["groq"].mock(return_value=draft([FIRST, "I built pipelines in Python and Spark."]))
    last = (await letters.states(own_words="I like kiosks."))[-1]
    asked = json.loads(net["groq"].calls[0].request.content)["messages"]
    assert "ABOUT THEM" in asked[0]["content"]
    assert f"From acme.example: {KIOSKS.note.says}" in asked[1]["content"]
    assert "1 note about them" in last["steps"][0]["found"]
    [line] = [
        sentence for line in last["lines"] for sentence in line["sentences"]
        if sentence["text"] == FIRST
    ]  # fmt: skip
    assert {"text": KIOSKS.note.says, "where": "From acme.example"} in line["ad"]


@pytest.mark.db
async def test_the_agent_looks_an_employer_up(
    app: FastAPI, user_id: uuid.UUID, ids: dict[Opening, int], net: respx.MockRouter
) -> None:
    await knows(app, KIOSKS, MOVED)
    steps: list[Step] = []

    async def listen(step: Step) -> None:
        steps.append(step)

    desk = await desk_of(app, user_id, listen)
    assert "about_employer" not in [tool.name for tool in tools_for(desk)]
    desk.they_wrote = ["What do acme's customers say? Tell me about the company."]
    assert "about_employer" in [tool.name for tool in tools_for(desk)]
    said = await call(desk, "about_employer", id=ids[PIPELINES])
    assert "- They build the terminals of 300 kiosks. (From acme.example)" in said
    assert steps[-1].found == "2 notes from acme.example"
    assert not net["search"].called
    # An answer may say what the notes say, and nothing more.
    line = f"#{ids[PIPELINES]}: They build the terminals of 300 kiosks."
    assert await _note(desk, line) == "They build the terminals of 300 kiosks."
    assert "harbours" not in await _note(desk, f"#{ids[PIPELINES]}: They run 40 harbours.")


async def _note(desk: Desk, line: str) -> str:
    checked = await check_answer(desk, f"Here's what I found.\n{line}", "Tell me about them")
    return " ".join(note.text for note in checked.jobs)


@pytest.mark.db
async def test_the_agent_reads_up_on_them(
    app: FastAPI, user_id: uuid.UUID, ids: dict[Opening, int], net: respx.MockRouter,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    page = "Acme builds the terminals of 300 kiosks in Finland."
    hit = {"url": "https://news.example/a", "title": "Acme", "content": page}
    net["search"].respond(json={"results": [hit]})
    written = {
        "about": "does", "says": "They build the terminals of 300 kiosks in Finland.", "page": 1,
        "quote": "the terminals of 300 kiosks in Finland",
    }  # fmt: skip
    net["cloudflare"].mock(return_value=model_reply({"notes": [written], "open": []}))
    monkeypatch.setattr("landswell.agent.employers.Outside", lambda: Outside(Sites({})))
    desk = await desk_of(app, user_id)
    said = await call(desk, "about_employer", id=ids[FERRIES])
    assert "- They build the terminals of 300 kiosks in Finland. (From news.example)" in said


@pytest.mark.db
async def test_nothing_known_and_nobody_to_ask(
    app: FastAPI, user_id: uuid.UUID, ids: dict[Opening, int], net: respx.MockRouter,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    monkeypatch.setattr("landswell.agent.employers.Outside", lambda: Outside(Sites({})))
    steps: list[Step] = []

    async def listen(step: Step) -> None:
        steps.append(step)

    desk = await desk_of(app, user_id, listen)
    said = await call(desk, "about_employer", id=ids[FERRIES])
    assert said.startswith("Nothing is known about")
    assert steps[-1].status == "failed"
    assert "no open job" in await call(desk, "about_employer", id=987_654)
