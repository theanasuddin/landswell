"""What employers' forms ask: out of a job board, off a web page, or as somebody copied them."""

import pytest
import respx

from landswell.core.outside import CannotOpen, Outside
from landswell.forms.boards import Place, read_form
from landswell.forms.limits import limit_in, only_a_limit
from landswell.forms.page import form_on
from landswell.forms.pasted import form_in
from landswell.forms.shapes import Field, Form
from landswell.forms.sorting import CONSENT, Mine, plain_label, sorted_out
from landswell.letters.wishes import wants_own_words
from landswell.sources.base import Board, BoardNotFound, make_client
from tests.web_helpers import Sites

MIRA = Mine(
    name="Mira Lind",
    email="mira@example.com",
    phone="+358 40 000 0000",
    place="Tampere, Finland",
    links=("https://linkedin.com/in/mira", "https://github.com/mira", "https://mira.example"),
    employer="Saunavuoro",
    role="Backend developer",
)


def asked(form: Form | None) -> list[tuple[str, str]]:
    assert form is not None
    return [(each.kind, each.asked) for each in form.fields]


def parts(form: Form | None) -> dict[str, str]:
    assert form is not None
    return {each.field.asked: each.part for each in sorted_out(form.fields, MIRA)}


# Limits


@pytest.mark.parametrize(
    ("text", "limit"),
    [
        ("Why us? (max 500 characters)", 500),
        ("0/1000", 1000),
        ("0 / 500 characters", 500),
        ("500 characters remaining", 500),
        ("enintään 1 000 merkkiä", 1000),
        ("Max 2000 tecken", 2000),
        ("max. 1.500 Zeichen", 1500),
        ("Between 100 and 500 characters", 500),
        ("Describe it in 200-300 words", 1650),
        ("Minimum 50 words, maximum 200 words", 1100),
        ("At least 100 characters", None),
        ("We work 24/7", None),
        ("How did you do 3/4 of it in 5 years?", None),
        ("Describe yourself in 5 words", None),
    ],
)
def test_how_long_an_answer_can_be(text: str, limit: int | None) -> None:
    assert limit_in(text) == limit


def test_a_line_that_is_only_a_limit() -> None:
    assert only_a_limit("Limit your answer to 300 words.") == 1650
    assert only_a_limit("0/500") == 500
    assert only_a_limit("Tell us in at most 300 words why you want this job.") is None


# Who can answer


@pytest.mark.parametrize(
    ("label", "yours"),
    [
        ("First Name *", "Mira"),
        ("Sukunimi (pakollinen)", "Lind"),
        ("What's the name you'd prefer us to use in the interviews?", "Mira Lind"),
        ("E-mail address", "mira@example.com"),
        ("Puhelinnumero", "+358 40 000 0000"),
        ("LinkedIn Profile / Website", "https://linkedin.com/in/mira"),
        ("Please add the link to your LinkedIn page.", "https://linkedin.com/in/mira"),
        ("GitHub URL", "https://github.com/mira"),
        ("Portfolio", "https://mira.example"),
        ("Location (City)", "Tampere"),
        ("Where are you currently based (country)?", "Finland"),
        ("City and country", "Tampere, Finland"),
        ("Asuinpaikka", "Tampere, Finland"),
        ("Postcode", None),
        ("Current company (if applicable)", "Saunavuoro"),
        ("Current job title", "Backend developer"),
    ],
)
def test_what_is_on_the_profile(label: str, yours: str) -> None:
    [found] = sorted_out([Field(asked=label)], MIRA)
    assert (found.part, found.yours) == ("details", yours)


def test_a_detail_that_the_profile_lacks() -> None:
    [found] = sorted_out([Field(asked="Phone")], Mine(name="Mira Lind"))
    assert (found.part, found.yours) == ("details", None)


def test_who_answers() -> None:
    fields = [
        Field(asked="Name a project you're proud of"),
        Field(asked="Why do you want to live in Turku?", kind="long"),
        Field(asked="Your salary expectation?"),
        Field(asked="Do you need a visa?", kind="choice", options=("Yes", "No")),
    ]
    found = sorted_out(fields, MIRA)
    assert [each.part for each in found] == ["write", "write", "you", "pick"]
    # A single line holds less than a box does.
    assert [each.max_chars for each in found] == [255, None, 255, None]
    assert found[2].why == "Only you know what you'd like to earn."


def test_labels_without_what_forms_add() -> None:
    assert plain_label("Why us? * ") == "Why us?"
    assert plain_label("Motivation (optional):") == "Motivation"
    assert plain_label("Palkkatoive (pakollinen)") == "Palkkatoive"


def test_what_only_asks_for_permission() -> None:
    for said in (
        "I agree to the processing of my data",
        "Yes, Hiisi Games can contact me directly about future job opportunities.",
        "Hyväksyn tietosuojaselosteen",
        "By applying, you accept our terms",
    ):
        assert CONSENT.search(said), said
    for said in ("How do you get a team to agree?", "Tell us what you understand by quality."):
        assert not CONSENT.search(said), said


def test_forms_that_want_no_text_from_a_machine() -> None:
    for said in (
        "I agree to use only my own words in this application.",
        "The use of AI or other generated content will disqualify my application.",
        "Please answer without ChatGPT. We want to read your own words.",
    ):
        assert wants_own_words(said), said
    for said in (
        "Tell us in your own words why you want this job.",
        "How do you use AI in your daily work?",
        "We use AI to look at applications, and a person makes the final decision.",
    ):
        assert not wants_own_words(said), said


# Copied from a page


def test_a_copied_form() -> None:
    form = form_in("""\
Apply for this job
* indicates a required field
First Name*
Email*
Phone
Resume/CV*
Attach
Dropbox
Google Drive
Accepted file types: pdf, doc, docx, txt, rtf
Cover Letter
Attach
LinkedIn Profile
Why do you want to work at Hiisi Games?*
We read every answer ourselves, so take your time.
Tell us about a feature you shipped and are proud of (max 300 words)
*
0/1650
What is your notice period?*
Do you require visa sponsorship to work in Finland?*
Select...
How many years have you worked with Kotlin?
0-1
2-4
5+
By clicking submit you agree to our privacy policy.
Submit application
""")
    assert (form.cv, form.letter) == ("required", "optional")
    assert asked(form) == [
        ("long", "Why do you want to work at Hiisi Games?"),
        ("long", "Tell us about a feature you shipped and are proud of (max 300 words)"),
        ("long", "What is your notice period?"),
        ("choice", "Do you require visa sponsorship to work in Finland?"),
        ("choice", "How many years have you worked with Kotlin?"),
    ]
    why, feature, _, _, years = form.fields
    assert why.question == (
        "Why do you want to work at Hiisi Games? We read every answer ourselves, so take your time."
    )
    assert (feature.required, feature.max_chars) == (True, 1650)
    assert years.options == ("0-1", "2-4", "5+")
    assert years.required is None


def test_a_copied_form_in_finnish() -> None:
    form = form_in("""\
Hakemus
Etunimi *
Miksi haet juuri meille? *
Enintään 1000 merkkiä
Palkkatoive (€/kk) *
Kerro projektista, josta olet ylpeä.
0 / 1500 merkkiä
Milloin voit aloittaa?
Hyväksyn tietosuojaselosteen *
Lähetä hakemus
""")
    assert [(each.asked, each.max_chars) for each in form.fields] == [
        ("Miksi haet juuri meille?", 1000),
        ("Palkkatoive (€/kk)", None),
        ("Kerro projektista, josta olet ylpeä.", 1500),
        ("Milloin voit aloittaa?", None),
    ]
    assert list(parts(form).values()) == ["write", "you", "write", "you"]


def test_a_few_questions_from_an_email() -> None:
    form = form_in("""\
1. Why do you want this job?
2. What would you do in your first month?
3. Describe a conflict in your team and how you solved it. Max 500 characters.
- Why do you want this job?
""")
    assert asked(form) == [
        ("long", "Why do you want this job?"),
        ("long", "What would you do in your first month?"),
        ("long", "Describe a conflict in your team and how you solved it. Max 500 characters."),
    ]
    assert form.fields[2].max_chars == 500


def test_headings_are_no_questions() -> None:
    assert asked(form_in("What we offer\nHow we work\nA sauna on the roof.\nYour motivation")) == [
        ("long", "Your motivation")
    ]
    assert not form_in("We build games.\nApply now")


def test_a_copied_form_that_wants_your_own_words() -> None:
    form = form_in("Motivation *\nPlease answer in your own words, no AI-generated answers.")
    assert form.by_hand == "Please answer in your own words, no AI-generated answers."
    assert asked(form) == [("long", "Motivation")]


# On a web page

PAGE = """
<html><body>
<form action="/search"><input name="q" type="search" placeholder="Search jobs"></form>
<form id="job-application-form" method="post">
  <input type="hidden" name="token" value="1">
  <fieldset><legend>Do you live in Finland?<sup>*</sup><span>Required</span>
    <div>Our office is in Oulu.</div></legend>
    <input type="radio" name="a[0]" id="yes"><label for="yes">Yes</label>
    <input type="radio" name="a[0]" id="no"><label for="no">No</label>
  </fieldset>
  <label for="first">First name<sup>*</sup></label><input id="first" type="text" maxlength="50">
  <div><div id="why">What draws you to peat bogs?</div>
    <textarea aria-labelledby="why" maxlength="600" required></textarea></div>
  <ul><li><div>Have you written firmware? <b>✱</b></div>
    <div><textarea name="cards[1]"></textarea></div></li></ul>
  <label>How many sensors have you lost? <input type="text" name="lost"></label>
  <label for="team">Which team?</label>
  <select id="team"><option value="">Pick one</option><option value="1">Bogs</option>
    <option value="2">Clouds</option></select>
  <label for="cv_url">Upload CV<sup>*</sup></label><input id="cv_url" disabled>
  <label for="letter">Cover letter</label><textarea id="letter"></textarea>
  <label for="extra">Work samples</label><input id="extra" type="file">
  <label><input type="checkbox" name="ok"> I agree to the privacy policy</label>
  <button type="submit">Apply</button>
</form></body></html>
"""


def test_a_form_on_a_page() -> None:
    form = form_on(PAGE.encode())
    assert asked(form) == [
        ("choice", "Do you live in Finland?"),
        ("line", "First name"),
        ("long", "What draws you to peat bogs?"),
        ("long", "Have you written firmware?"),
        ("line", "How many sensors have you lost?"),
        ("choice", "Which team?"),
    ]
    assert form is not None
    lives, _, why, firmware, lost, team = form.fields
    assert (lives.options, lives.hint, lives.required) == (
        ("Yes", "No"),
        "Our office is in Oulu.",
        True,
    )
    assert (why.max_chars, why.required, firmware.required, lost.required) == (
        600,
        True,
        True,
        False,
    )
    assert team.options == ("Bogs", "Clouds")
    assert (form.cv, form.letter, form.files) == ("required", "optional", ("Work samples",))


def test_pages_without_such_a_form() -> None:
    sign_in = "<form><input type=email><input type=password><input name=a><input name=b></form>"
    for page in ("", "<p>Hello</p>", "<form><input name=q><button>Go</button></form>", sign_in):
        assert form_on(page.encode()) is None


# From a job board

GREENHOUSE = "https://boards-api.greenhouse.io/v1/boards/hiisi/jobs/77?questions=true"


def _question(label: str, kind: str, *, required: bool = True, **more: object) -> dict[str, object]:
    return {"label": label, "required": required, "fields": [{"type": kind, "values": []}], **more}


async def _read(place: Place, outside: Outside | None = None) -> Form | None:
    async with make_client() as client:
        return await read_form(client, outside or Outside(Sites({})), place)


@respx.mock
async def test_a_form_at_greenhouse() -> None:
    both = [{"type": "input_file", "name": "resume"}, {"type": "textarea", "name": "resume_text"}]
    pick = [{"type": "multi_value_single_select", "values": [{"label": "Yes"}, {"label": "No"}]}]
    questions = [
        _question("First Name", "input_text"),
        {"label": "Resume/CV", "required": True, "fields": both},
        {"label": "Cover Letter", "required": False, "fields": both},
        _question("LinkedIn Profile", "input_text", required=False, description="<p>A link.</p>"),
        _question("Why games?", "textarea", description="<p>Tell us in 100 words.</p>"),
        _question("Your longest project", "input_text", required=False),
        _question("Portfolio &amp; code", "input_file", required=False),
        {"label": "I agree to use only my own words.", "required": True, "fields": pick},
        {"label": "Something else", "required": True, "fields": []},
    ]
    respx.get(GREENHOUSE).respond(json={"questions": questions})
    form = await _read(Place(Board("greenhouse", "hiisi"), "77", "https://x.example"))
    assert parts(form) == {
        "First Name": "details",
        "LinkedIn Profile": "details",
        "Why games?": "write",
        "Your longest project": "write",
        "I agree to use only my own words.": "pick",
    }
    assert form is not None
    assert (form.cv, form.letter, form.files) == ("required", "optional", ("Portfolio & code",))
    assert form.by_hand == "I agree to use only my own words."
    why, longest = form.fields[2], form.fields[3]
    assert (why.question, why.max_chars) == ("Why games? Tell us in 100 words.", 550)
    assert (longest.max_chars, longest.required) == (255, False)
    assert form.fields[4].options == ("Yes", "No")


@respx.mock
async def test_a_job_that_greenhouse_has_taken_down() -> None:
    respx.get(GREENHOUSE).respond(404)
    with pytest.raises(BoardNotFound):
        await _read(Place(Board("greenhouse", "hiisi"), "77", "https://x.example"))


@respx.mock
async def test_a_form_at_recruitee() -> None:
    offer = {
        "id": 5,
        "slug": "game-designer",
        "options_cv": "required",
        "options_cover_letter": "off",
        "open_questions": [
            {"body": "Which genres?", "kind": "multi_choice", "position": 2, "required": False,
             "open_question_options": [{"body": "Puzzles &amp; words"}]},
            {"body": "What do you play?", "kind": "text", "position": 1, "required": True},
            {"body": "Watch this", "kind": "video", "position": 3},
        ],
    }  # fmt: skip
    respx.get("https://hiisi.recruitee.com/api/offers/").respond(json={"offers": [offer]})
    for key in ("5", "game-designer"):
        form = await _read(Place(Board("recruitee", "hiisi"), key, "https://x.example"))
        assert asked(form) == [("long", "What do you play?"), ("choice", "Which genres?")]
        assert form is not None
        assert (form.cv, form.letter) == ("required", None)
        assert form.fields[1].options == ("Puzzles & words",)
    assert await _read(Place(Board("recruitee", "hiisi"), "6", "https://x.example")) is None


async def test_a_form_at_teamtailor() -> None:
    job = "https://hiisi.teamtailor.com/jobs/12-game-designer"
    place = Place(Board("teamtailor", "hiisi"), "12", f"{job}?utm_source=x")
    form = await _read(place, Outside(Sites({f"{job}/applications/new": PAGE})))
    assert form is not None and len(form.fields) == 6
    rules = {"https://hiisi.teamtailor.com/robots.txt": "User-agent: *\nDisallow: /jobs/"}
    from landswell.core import outside

    outside._RULES.clear()
    with pytest.raises(CannotOpen):
        await _read(place, Outside(Sites({f"{job}/applications/new": PAGE, **rules})))
    outside._RULES.clear()


async def test_boards_that_keep_their_forms_to_themselves() -> None:
    for ats in ("ashby", "lever"):
        assert await _read(Place(Board(ats, "hiisi"), "1", "https://x.example")) is None
