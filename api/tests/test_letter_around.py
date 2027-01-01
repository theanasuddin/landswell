"""What people put on the page around a letter, and how it goes with the CV beside it."""

import uuid
from dataclasses import replace
from datetime import date
from io import BytesIO
from typing import Any

import httpx
import pytest
from docx import Document
from fastapi import FastAPI
from pydantic import ValidationError
from sqlalchemy import update

from landswell.attachments.together import left_off
from landswell.cv.wording import WORDINGS
from landswell.db.models import Job as JobRow
from landswell.db.models import ProfileItem
from landswell.letters.around import Around, with_own
from landswell.typeset.design import STYLES, Choices, StyleName
from landswell.typeset.example import example_cv, example_letter
from landswell.typeset.fit import fit
from landswell.typeset.paper import CvPaper
from landswell.typeset.word import as_word
from tests.agent_helpers import Opening, set_up
from tests.conftest import TokenFactory, auth
from tests.letter_helpers import Letters, code
from tests.test_typeset import read

TODAY = date(2026, 12, 24)
LETTER, CV = example_letter(TODAY), example_cv(TODAY)
PAY = "I'd like to earn 4,300 euros a month, and I could start on 1 March."
OWN = "Dear Acme team,\n\nI built pipelines in Python and Spark.\n\nKind regards,\nTest Person"


# Their own paragraph


def test_their_own_paragraph_stands_before_the_goodbye() -> None:
    body = "Dear Acme team,\n\nI like scales.\n\nBest regards,\nMira Lind"
    assert with_own(body, PAY) == (
        f"Dear Acme team,\n\nI like scales.\n\n{PAY}\n\nBest regards,\nMira Lind"
    )
    # Without a goodbye it comes last, and without a paragraph or a letter nothing changes.
    assert with_own("I like scales.\n", PAY) == f"I like scales.\n\n{PAY}"
    assert with_own(body, "") == body
    assert with_own("", PAY) == ""
    # The same words in the middle are no goodbye.
    twice = "Hi,\n\nBest regards,\n\nthat's how he began.\n\nOne.\n\nTwo.\n\nBest regards,\nMira"
    assert with_own(twice, PAY).endswith(f"Two.\n\n{PAY}\n\nBest regards,\nMira")


def test_what_there_is_room_for() -> None:
    page = Around(subject="  Data  Engineer,\nref. 1017 ", address=[" Acme Oy ", "", "Kaivokatu 1"])
    assert (page.subject, page.address) == ("Data Engineer, ref. 1017", ["Acme Oy", "Kaivokatu 1"])
    assert page and not Around(address=["", " "])
    for wrong in ({"address": ["a"] * 6}, {"subject": "a" * 161}, {"own": "a" * 1_501}):
        with pytest.raises(ValidationError):
            Around.model_validate(wrong)


# On paper

FULL = replace(
    LETTER,
    headed="Data Engineer, reference 1017",
    address=("Tuulikello Energy Oy", "Saara Ahola", "Satamakatu 1, 33200 Tampere"),
    enclosed=("CV", "Work certificate, Saunavuoro"),
)


@pytest.mark.parametrize("style", STYLES)
async def test_it_is_on_the_page(style: StyleName) -> None:
    found = (await fit(FULL, STYLES[style])).printed
    text = read(found.pdf)
    assert found.pages == 1
    assert "data engineer, reference 1017" in text.lower()
    assert "application for" not in text.lower()
    # One after the other, and not on one line.
    for line in FULL.address:
        assert line in text
    assert LETTER.place not in text
    assert text.endswith("Enclosed: CV; Work certificate, Saunavuoro")


def test_it_is_in_the_word_file_too() -> None:
    lines = [each.text for each in Document(BytesIO(as_word(FULL, STYLES["classic"]))).paragraphs]
    assert "Data Engineer, reference 1017" in lines
    assert "Saara Ahola" in lines
    assert lines[-1] == "Enclosed: CV; Work certificate, Saunavuoro"


# Dates


@pytest.mark.parametrize(
    ("language", "words", "numbers"),
    [
        ("en", "Aug 2024 \u2013 Present", "08/2024 \u2013 Present"),
        ("fi", "elokuu 2024 \u2013", "8/2024 \u2013"),
        ("sv", "augusti 2024 \u2013", "8/2024 \u2013"),
        ("de", "August 2024 \u2013 heute", "08/2024 \u2013 heute"),
    ],
)
def test_dates_in_words_and_in_numbers(language: Any, words: str, numbers: str) -> None:
    said = WORDINGS[language]
    assert said.dates("2024-08", None, True, "words") == words
    assert said.dates("2024-08", None, True, "numbers") == numbers
    assert said.dates("2024-08", None, True) in (words, numbers)
    # A year on its own stays one.
    assert said.dates("2019", "2021", False, "words") == "2019 \u2013 2021"


@pytest.mark.parametrize("style", STYLES)
async def test_dates_the_way_they_want_them(style: StyleName) -> None:
    usual = read((await fit(CV, STYLES[style])).printed.pdf)
    design = Choices(style=style, dates="numbers").design("en")
    numbers = read((await fit(CV, design)).printed.pdf)
    assert "Aug 2024" in usual and "08/2024" not in usual
    assert "08/2024" in numbers and "Aug 2024" not in numbers


# With the CV beside it


def _without(*titles: str) -> CvPaper:
    sections = tuple(
        replace(each, entries=tuple(entry for entry in each.entries if entry.title not in titles))
        for each in CV.cv.sections
    )
    return replace(CV, cv=replace(CV.cv, sections=sections, skills=("Python", "Go", "dbt")))


def _items(*names: tuple[str, str, str]) -> list[ProfileItem]:
    return [ProfileItem(kind=kind, title=title, organization=where) for kind, title, where in names]


ITEMS = _items(
    ("experience", "Backend developer", "Saunavuoro Oy"),
    ("project", "Bus times on a map", ""),
    ("project", "Go", ""),
)


@pytest.mark.parametrize(
    ("letter", "note"),
    [
        ("I built Bus times on a map.", "Bus times on a map, and this CV leaves it out."),
        ("Bus times on a map taught me dbt.",
         "Bus times on a map and dbt, and this CV leaves them out."),
        ("At Saunavuoro I write Python.", None),
        ("I'll go by bus.", None),
        ("", None),
    ],
)  # fmt: skip
def test_what_the_letter_names_and_the_cv_leaves_out(letter: str, note: str | None) -> None:
    cv = _without("Bus times on a map").cv
    # With room for two skills, dbt stays out.
    found = left_off(letter, cv, ITEMS, 2)
    assert found == ([f"Your letter names {note}"] if note else [])


# Through the API

JOB = Opening("Data Engineer", ("Python",))


@pytest.fixture
async def letters(
    app: FastAPI, client: httpx.AsyncClient, make_token: TokenFactory, db: None
) -> Letters:
    user_id = uuid.uuid4()
    ids = await set_up(app, user_id, JOB)
    desk = Letters(client, auth(make_token(user_id=user_id)))
    desk.application = (await desk.done("PUT", f"/jobs/{ids[JOB]}/saved"))["id"]
    return desk


@pytest.mark.db
async def test_around_a_letter(letters: Letters, app: FastAPI) -> None:
    async with app.state.sessionmaker() as session:
        said = "<p>Send us your CV and a letter with your salary expectations.</p>"
        await session.execute(update(JobRow).values(description_html=said))
        await session.commit()
    letter = await letters.own(OWN)
    there = letter["around"]
    assert (there["subject"], there["own"], there["lists_files"]) == ("", "", False)
    assert there["usual_subject"] == "Application for Data Engineer"
    assert there["usual_address"][0] == "Acme"
    await letters.done("POST", f"/texts/{letter['id']}/approve")
    pack = await letters.done("GET", f"/applications/{letters.application}/pack")
    assert any("what you'd like to earn" in note for note in pack["notes"])

    wanted = {"subject": "Ref. 1017", "address": ["Acme Oy", "HR"], "own": PAY, "lists_files": True}
    changed = await letters.done("PUT", f"/texts/{letter['id']}/around", **wanted)
    # It's what they say, so there's nothing to approve again.
    assert changed["status"] == "approved"
    assert changed["body"] == OWN
    assert PAY in changed["whole"]
    assert changed["around"]["subject"] == "Ref. 1017"

    pack = await letters.done("GET", f"/applications/{letters.application}/pack")
    assert not any("what you'd like to earn" in note for note in pack["notes"])
    answer = await letters.ask("GET", f"/texts/{letter['id']}/pdf")
    text = read(answer.content)
    on_paper = PAY.replace("'", "\u2019")
    assert on_paper in text and "Ref. 1017" in text and text.endswith("Enclosed: CV")
    both = read((await letters.ask("GET", f"/applications/{letters.application}/pack/pdf")).content)
    assert on_paper in both

    # Another version of the letter keeps it.
    edited = await letters.done(
        "PUT", f"/texts/{letter['id']}", body=OWN.replace("Python and Spark", "Spark and Python")
    )
    assert edited["around"]["own"] == PAY


@pytest.mark.db
async def test_only_letters_have_something_around_them(letters: Letters) -> None:
    answer = await letters.done(
        "POST", f"/applications/{letters.application}/answers", question="Why us?", max_chars=None
    )
    assert answer["around"] is None
    refused = await letters.ask("PUT", f"/texts/{answer['id']}/around", own=PAY)
    assert code(refused) == (404, "not_found")
