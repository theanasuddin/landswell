"""What an ad wants to read in a letter, and what of it gets into the plan."""

from dataclasses import replace

import pytest

from landswell.attachments.asked import asked_in
from landswell.letters.instructions import letter_shape
from landswell.letters.plan import plan_for
from landswell.letters.wishes import Wishes, left_to_say, wishes_in
from tests.letter_helpers import grounds
from tests.two_languages import ENGLISH, FINNISH, SWEDISH


def wishes(*lines: str) -> Wishes:
    return wishes_in("".join(f"<p>{line}</p>" for line in lines))


def test_what_a_university_wants_to_read() -> None:
    found = wishes_in(ENGLISH)

    assert found.say == (
        "A motivation letter (maximum two pages) describing your research experience, your "
        "methods, and a computational problem that you have solved.",
        "Please also explain what you would bring to our group.",
    )
    assert (found.most_pages, found.length) == (2, "page")
    assert (found.pay, found.start, found.by_hand) == (None, None, None)
    # Said twice, and wished for once
    assert wishes_in(FINNISH + ENGLISH) == found
    assert wishes_in(FINNISH).say == (
        "Motivaatiokirjeen (enintään kaksi sivua), jossa kuvaat tutkimuskokemustasi ja "
        "osaamistasi.",
        "Kerro myös, mitä toisit ryhmäämme.",
    )
    assert (wishes_in(SWEDISH).most_pages, len(wishes_in(SWEDISH).say)) == (1, 1)


@pytest.mark.parametrize(
    "sentence",
    [
        "Send a cover letter outlining your interest in the role.",
        "In your application, tell us about a payment system you've worked on.",
        "Skip the formal cover letter and tell us, in your own words, why this role caught your "
        "attention.",
        "Tell us in your application which area you know best.",
        "Kirjoita hakemuskirje, jossa kerrot miksi haluat juuri meille.",
        "Wir freuen uns auf dein Anschreiben, in dem du uns erzählst, warum du zu uns passt.",
    ],
)
def test_a_wish_in_one_sentence(sentence: str) -> None:
    found = wishes("We make timetables.", sentence, "Welcome!")
    assert (found.say, found.length) == ((sentence,), "usual")


def test_a_list_of_questions() -> None:
    found = wishes_in(
        "<p>In your cover letter, please tell us:</p><ul><li>Why you want to work here</li>"
        "<li>What you would build first</li><li>Your salary expectations</li></ul><p>Hello.</p>"
    )
    assert found.say == ("Why you want to work here", "What you would build first")
    assert found.pay == "Your salary expectations"


@pytest.mark.parametrize(
    "sentence",
    [
        "Send your CV and cover letter today.",
        "Please send your application including your CV and cover letter (yes, we read them!).",
        "Write your cover letter in English.",
        "No CV or cover letter will be accepted by email.",
        "Kerro hakemuksessasi, jos tarvitset erityistä tukea.",
        "Tell us in your application if you need any adjustments for the interview.",
        "You explain your choices to customers and describe your designs.",
        "Our platform lets people write a letter about why they moved.",
    ],
)
def test_sentences_that_wish_for_nothing(sentence: str) -> None:
    assert wishes(sentence) == Wishes()


def test_what_only_the_person_can_answer() -> None:
    both = "Send us your application, your salary request and your earliest start date."
    assert (wishes(both).pay, wishes(both).start, wishes(both).say) == (both, both, ())
    mixed = wishes("Kirjoita hakemuskirje, jossa kerrot miksi haluat meille, ja palkkatoiveesi.")
    # No model hears about the pay.
    assert mixed.say == ("Kirjoita hakemuskirje, jossa kerrot miksi haluat meille …",)
    assert mixed.pay
    # These don't ask.
    for sentence in (
        "The start date is as soon as possible, so apply now.",
        "Mikäli palkkaodotuksesi on korkeampi, perustele se hakemuksessasi.",
        "We have clear salary requirements for every level.",
    ):
        assert wishes(sentence) == Wishes(), sentence

    asked = wishes(both)
    assert left_to_say(asked, "Dear Havu team,") == [
        "The ad asks what you'd like to earn and when you could start. Say it in the letter or "
        "in the form."
    ]
    assert left_to_say(asked, "I can start on 1 March, and I'd like to earn €4,800 a month.") == []
    assert left_to_say(Wishes(), "") == []


@pytest.mark.parametrize(
    ("sentence", "is_one"),
    [
        ("Please don't use AI to write your application.", True),
        ("Write your cover letter by hand.", True),
        ("We don't read applications that were written by ChatGPT.", True),
        ("Kirjoita hakemus itse, ilman tekoälyä.", True),
        ("AI tools may support parts of our hiring process, but people decide.", False),
        ("We may use AI to sort applications, not to make the final decisions.", False),
        ("You write tests with AI and without it.", False),
    ],
)
def test_ads_that_want_no_text_from_a_machine(sentence: str, is_one: bool) -> None:
    assert (wishes(sentence).by_hand is not None) is is_one


@pytest.mark.parametrize(
    ("line", "pages"),
    [
        ("Send your CV (max 2 pages) and a one-page cover letter.", {"cv": 2, "letter": 1}),
        ("Attach a CV of at most three pages and a cover letter.", {"cv": 3, "letter": None}),
        ("Liitä hakemuskirje, korkeintaan yhden sivun mittainen.", {"letter": 1}),
        ("Bifoga ett personligt brev, högst två sidor.", {"letter": 2}),
        ("Sende uns dein Anschreiben (maximal eine Seite).", {"letter": 1}),
        ("Send a cover letter. We have up to 40 pages of guides for you.", {"letter": None}),
    ],
)
def test_how_many_pages(line: str, pages: dict[str, int | None]) -> None:
    found = asked_in(f"<p>{line}</p>").documents
    assert {ask.what: ask.most_pages for ask in found} == pages


def test_a_list_ends() -> None:
    ad = (
        "<p>Attach the following to your application:</p><ul><li>Your CV</li></ul>"
        "<h3>What we offer</h3><ul><li>Certificates for the courses that you take</li></ul>"
    )
    assert [ask.what for ask in asked_in(ad).documents] == ["cv"]


# What becomes of them


ASKED = ("A letter describing your research experience.", "Tell us what you would bring.")


def test_the_plan_goes_by_them() -> None:
    there = replace(grounds(), wishes=ASKED)
    plan, without = plan_for(there, "page"), plan_for(grounds())
    assert plan and without

    assert f"ASKED: {ASKED[0]} {ASKED[1]}" in str(plan)
    assert "what it wants to read" in plan.in_words
    assert "ASKED" not in str(without) and "what it wants" not in without.in_words
    # A page has room for more of their work.
    assert len(plan.more) > len(without.more) and len(plan.closest) >= len(without.closest)


def test_the_instructions_name_them_only_when_there_are_some() -> None:
    plain = letter_shape(opens="them", gap=True, may_confess=False)
    asked = letter_shape(opens="them", length="page", gap=True, may_confess=False, asked=True)
    assert "ASKED" not in plain and "140 to 210 words" in plain
    assert "ASKED" in asked and "250 to 350 words" in asked
    for shape in (plain, asked):
        assert "{" not in shape
