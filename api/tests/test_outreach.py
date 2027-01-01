"""Emails to employers without a database: what has happened, the plain versions, whom to write to,
and which email makes sense when."""

import re
from datetime import UTC, date, datetime, time
from typing import Any

import pytest

from landswell.db.models import Interview, Job, JobRequirements
from landswell.letters.claims import SO_FAR, Entry, Grounds
from landswell.letters.review import review
from landswell.letters.text import lines_of
from landswell.llm.grounding import Line, skills_in
from landswell.outreach import instructions
from landswell.outreach.offers import Earlier, offers
from landswell.outreach.people import (
    Person,
    applications_go_to,
    at_interviews,
    in_the_ad,
    put_together,
)
from landswell.outreach.plain import Recipient, bye, hello, plain, subject_of
from landswell.outreach.purposes import ANSWER_IN, FOR_A_MODEL, PURPOSES, Purpose
from landswell.outreach.situation import Situation, on
from landswell.voice.voice import Voice

TODAY = date(2027, 1, 7)
NEEA = Recipient("Neea Turunen", email="neea@kaarnavene.example")


def talk(held_on: date, kind: str | None = "video", at: time | None = time(14)) -> Interview:
    return Interview(
        name="First talk", kind=kind, held_on=held_on, starts_at=at, people=["Petra Salo, lead"],
        created_at=datetime(2026, 12, 30, tzinfo=UTC),
    )  # fmt: skip


def now(**more: Any) -> Situation:
    there: dict[str, Any] = {
        "today": TODAY, "title": "Backend Developer", "company": "Kaarnavene Labs",
        "name": "Mira Lind", "phone": "+358 40 555 0101", "links": ("https://github.com/miralind/",),
    }  # fmt: skip
    return Situation(**there | more)


APPLIED = {"stage": "applied", "applied_on": date(2027, 1, 4)}


# What has happened


@pytest.mark.parametrize(
    ("day", "said"),
    [
        (date(2027, 1, 7), "today"),
        (date(2027, 1, 6), "yesterday"),
        (date(2027, 1, 8), "tomorrow"),
        (date(2027, 1, 4), "on Monday"),
        (date(2026, 12, 28), "on 28 December"),
        (date(2027, 1, 12), "on Tuesday 12 January"),
        (date(2025, 12, 28), "on 28 December 2025"),
    ],
)
def test_days_are_said_the_way_people_do(day: date, said: str) -> None:
    assert on(day, TODAY) == said


def test_a_model_hears_what_happened_and_no_names() -> None:
    there = now(**APPLIED, behind=talk(date(2027, 1, 6)), ahead=talk(date(2027, 1, 12)))
    assert [line.text for line in there.lines] == [
        "They applied for the Backend Developer job at Kaarnavene Labs on Monday.",
        "They had an interview (First talk) yesterday.",
        "They have an interview (First talk) on Tuesday 12 January.",
    ]
    assert not re.search("Petra|Mira|358", str(there.lines))
    [line] = now().lines
    assert line.text.startswith("They haven't applied")


# The plain versions


def whole(purpose: Purpose, there: Situation, said: str | None = None, **more: Any) -> str:
    paragraphs, _ = plain(purpose, there, Voice(), said, **more)
    return "\n\n".join(paragraphs)


@pytest.mark.parametrize("purpose", PURPOSES)
def test_every_plain_email_passes_our_own_checks(purpose: Purpose) -> None:
    there = now(**APPLIED, behind=talk(date(2027, 1, 6)))
    said = (
        "Is the job open to people who start in March?" if purpose != "thanks" else "the harbours"
    )
    paragraphs, ours = plain(purpose, there, Voice(), said, attached=["CV", "letter"])
    body = "\n\n".join([hello(NEEA, there, Voice()), *paragraphs, bye(there, Voice())])
    grounds = Grounds((), (), (), (), company="Kaarnavene Labs")
    found = review(body, grounds.with_own_words(said).with_facts(there.lines), vouched=ours)
    assert not [(each.text, each.habits) for each in found.sentences if each.habits]
    assert not found.in_doubt
    assert [line.kind for line in lines_of(body) if line.kind != "text"] == [
        "greeting", *["closing"] * 4,
    ]  # fmt: skip
    assert set(ours) <= {each.text for each in found.sentences}


def test_a_question_before_and_after_applying() -> None:
    assert whole("question", now(), "Is Finnish needed?").startswith(
        "I'd like to apply for the Backend Developer job, and one thing isn't clear to me yet."
    )
    several = whole("question", now(**APPLIED), "Is Finnish needed?\nWho's on the team?")
    assert several.startswith(
        "I applied for the Backend Developer job on Monday, and a few things aren't clear"
    )
    assert "\n\nIs Finnish needed?\n\nWho's on the team?\n\n" in several


@pytest.mark.parametrize(
    ("attached", "said"),
    [
        ((), "My CV is attached."),
        (("CV", "letter"), "My CV and letter are attached."),
        (("CV", "letter", "Degree"), "My CV, letter and one other document are attached."),
        (("CV", "Degree", "Reference"), "My CV and 2 other documents are attached."),
    ],
)
def test_an_application_names_what_is_attached(attached: tuple[str, ...], said: str) -> None:
    assert said in whole("application", now(), attached=attached)


def test_answering_an_invitation() -> None:
    there = now(stage="interview", ahead=talk(date(2027, 1, 12)))
    yes = "Thank you for the invitation. Tuesday 12 January at 14:00 works for me"
    assert whole("invitation", there) == f"{yes}, and I'll join through the link you sent."
    by_phone = now(stage="interview", ahead=talk(date(2027, 1, 12), "phone"))
    assert whole("invitation", by_phone) == f"{yes}. You can reach me on +358 40 555 0101."
    at_theirs = now(stage="interview", ahead=talk(date(2027, 1, 12), "on_site", None))
    assert "Tuesday 12 January works for me, and I'll come" in whole("invitation", at_theirs)
    assert "by Tuesday 12 January at 14:00" in whole(
        "invitation", now(stage="interview", ahead=talk(date(2027, 1, 12), "task"))
    )
    times = "on Wednesday after 12\non Thursday"
    no = whole("invitation", there, times, agrees=False)
    assert "doesn't work for me. I could make it on Wednesday after 12 or on Thursday." in no
    assert whole("invitation", there, agrees=False).endswith("Could we find another one?")


def test_a_word_of_thanks() -> None:
    there = now(stage="interview", behind=talk(date(2027, 1, 6)))
    said = whole("thanks", there, "how you plan the routes.")
    assert said.startswith(
        "Thank you for your time yesterday. I enjoyed talking about how you plan the routes."
    )
    assert "enjoyed" not in whole("thanks", there)


def test_subjects_say_which_job() -> None:
    there = now(ahead=talk(date(2027, 1, 12)))
    assert all("Backend Developer" in subject_of(each, there) for each in PURPOSES)
    assert subject_of("application", there) == "Application for Backend Developer, Mira Lind"
    assert subject_of("invitation", there) == "Interview for Backend Developer, 12 January"


def test_the_greeting_knows_who_reads_it() -> None:
    voice = Voice(greeting="Hi")
    assert hello(NEEA, now(), voice) == "Hi Neea,"
    assert hello(NEEA, now(countries=("DE",)), voice) == "Hi Neea Turunen,"
    assert hello(NEEA, now(), Voice(greeting="Dear")) == "Dear Neea Turunen,"
    assert hello(Recipient(email="jobs@kaarnavene.example"), now(), voice) == "Hi Kaarnavene team,"
    assert hello(None, now(), voice) == "Hi Kaarnavene team,"


def test_the_goodbye_says_where_to_reach_them() -> None:
    assert bye(now(), Voice(goodbye="Best")) == (
        "Best,\nMira Lind\n+358 40 555 0101\ngithub.com/miralind"
    )
    assert bye(now(name=None, phone=None, links=()), Voice(goodbye="Best")) == "Best,"


# What a model is told


def _as_grounds(given: str) -> tuple[Grounds, str]:
    """The facts of an example, as a real email would get them."""
    parts = dict(part.split(": ", 1) for part in re.split(r"\n(?=[A-Z ]+: )", given))
    so_far = [Line(each, SO_FAR) for each in re.split(r"(?<=\.) ", parts["SO FAR"])]
    work = Grounds((), (), (), (), company=re.split(" job at ", parts["SO FAR"])[1].split()[0])
    did = ""
    if closest := parts.get("CLOSEST"):
        found = re.match(r"(.*) \(([^,]+), ([^,]+), (.*)\)$", closest, re.S)
        assert found
        did, title, place, when = found.groups()
        where = f"{title}, {place}"
        lines = (Line(f"{where} ({when})"), *(Line(x, where) for x in re.split(r"(?<=\.) ", did)))
        entry = Entry(
            where, (place, place.split()[0]), lines, title=title, place=place, when=when,
            began=3.0, years=2.0,
        )  # fmt: skip
        ad = tuple(Line(each, "The work") for each in [parts.get("AD", "")] if each)
        work = Grounds(
            ad, ad, lines, lines, skills=skills_in(did), entries=(entry,), company=work.company
        )
    return work.with_own_words(parts.get("SAID ABOUT THIS JOB")).with_facts(so_far), did


def test_the_examples_only_say_what_they_were_given() -> None:
    """A model takes over the mistakes of its examples."""
    emails = instructions._EMAILS  # pyright: ignore[reportPrivateUsage]
    assert set(emails) == FOR_A_MODEL
    for purpose, email in emails.items():
        if "CLOSEST" not in email.given:
            continue
        grounds, _ = _as_grounds(email.given)
        found = review(email.written, grounds, opens="work")
        marked = [(s.text, s.doubts, s.habits, s.typos) for s in found.sentences]
        assert not [each for each in marked if any(each[1:])], purpose


@pytest.mark.parametrize("purpose", sorted(FOR_A_MODEL))
def test_the_instructions_have_no_holes(purpose: Purpose) -> None:
    for known in (True, False):
        told = instructions.for_an_email(purpose, Voice(), known=known)
        assert not re.search(r"\{\w+\}", told)
        assert ("ABOUT THEM" in told) == known


# Whom to write to


def ad(text: str) -> Job:
    return Job(title="Backend Developer", description_html=f"<p>{text}</p>")


@pytest.mark.parametrize(
    ("said", "address"),
    [
        (
            "Send your CV and letter to jobs@kaarnavene.example by Friday.",
            "jobs@kaarnavene.example",
        ),
        ("Please apply by email: jobs(at)kaarnavene.example", "jobs@kaarnavene.example"),
        ("Lähetä hakemuksesi osoitteeseen rekry@kaarnavene.example.", "rekry@kaarnavene.example"),
        ("Questions about the job? Write to neea@kaarnavene.example.", None),
        ("If you need help with the application, email help@kaarnavene.example.", None),
        ("Apply through the form.", None),
    ],
)
def test_where_an_ad_wants_applications(said: str, address: str | None) -> None:
    assert applications_go_to(f"<p>{said}</p>") == address


def test_everybody_is_there_once() -> None:
    needs = JobRequirements(
        contacts=[{"name": "Neea Turunen", "role": "team lead", "email": "Neea@kaarnavene.example"}]
    )
    found = in_the_ad(ad("Send your application to neea@kaarnavene.example."), needs)
    assert found == [
        Person("ad", "Neea Turunen", "team lead", "Neea@kaarnavene.example", is_in_the_ad=True,
               takes_applications=True)
    ]  # fmt: skip
    own = Person("own", "neea turunen", phone="+358 40 1", note="Met at a fair")
    [neea, petra] = put_together([own], found, at_interviews([talk(date(2027, 1, 6))]))
    assert (neea.source, neea.role, neea.phone, neea.note) == (
        "own", "team lead", "+358 40 1", "Met at a fair",
    )  # fmt: skip
    assert neea.takes_applications and neea.is_in_the_ad
    assert (petra.source, petra.name, petra.role) == ("interview", "Petra Salo", "lead")


# What makes sense now

ASK = Person("ad", "Neea Turunen", email="neea@kaarnavene.example", is_in_the_ad=True)
JOBS = Person(
    "ad", email="jobs@kaarnavene.example", is_in_the_ad=True, takes_applications=True
)  # fmt: skip


def sent(purpose: Purpose, day: date) -> Earlier:
    at = datetime.combine(day, time(9), UTC)
    return Earlier(purpose, at, at)


def whys(there: Situation, *people: Person, earlier: tuple[Earlier, ...] = ()) -> dict[str, str]:
    return {each.purpose: each.why for each in offers(there, people, earlier) if each.why}


def test_before_they_apply() -> None:
    assert whys(now()) == {}
    assert whys(now(), ASK, JOBS) == {
        "question": "The ad names Neea Turunen for questions.",
        "application": "The ad wants applications sent to jobs@kaarnavene.example.",
    }
    to = {each.purpose: each.to for each in offers(now(), (ASK, JOBS), ())}
    assert to == {"question": ASK, "application": JOBS, "other": ASK}
    assert whys(now(), ASK, earlier=(sent("question", TODAY),)) == {}


def test_after_they_have_applied() -> None:
    assert whys(now(**APPLIED), ASK) == {
        "note": "You applied on Monday, and the ad names Neea Turunen."
    }
    # Nobody to write to, and an address isn't a person.
    assert whys(now(**APPLIED), JOBS) == {}
    long_ago = now(stage="applied", applied_on=date(2026, 12, 20))
    waited = {"follow_up": "You applied 18 days ago, and nobody has answered yet."}
    assert whys(long_ago, ASK) == waited
    assert whys(long_ago, ASK, earlier=(sent("note", date(2027, 1, 4)),)) == {}
    assert whys(long_ago, ASK, earlier=(sent("follow_up", date(2026, 12, 31)),)) == waited


def test_around_interviews() -> None:
    there = now(stage="interview", behind=talk(date(2027, 1, 6)), ahead=talk(date(2027, 1, 12)))
    found = offers(there, (ASK, *at_interviews([talk(date(2027, 1, 6))])), ())
    assert [each.purpose for each in found[:2]] == ["invitation", "thanks"]
    assert [each.to and each.to.name for each in found[:2]] == ["Petra Salo", "Petra Salo"]
    answered = (sent("invitation", date(2026, 12, 31)), sent("thanks", date(2027, 1, 6)))
    assert whys(there, ASK, earlier=answered) == {}
    quiet = now(stage="interview", behind=talk(date(2026, 12, 29)))
    assert whys(quiet) == {"follow_up": "Your last interview was 9 days ago."}


def test_when_it_is_over() -> None:
    closed = {"stage": "closed", "since": date(2027, 1, 6)}
    assert set(whys(now(**closed, outcome="rejected"))) == {"feedback"}
    assert set(whys(now(**closed, outcome="withdrawn"))) == {"withdraw"}
    assert whys(now(**closed, outcome="no_answer")) == {}


def test_days_to_look_for_an_answer() -> None:
    assert set(ANSWER_IN) == set(PURPOSES) - {"invitation", "withdraw"}
