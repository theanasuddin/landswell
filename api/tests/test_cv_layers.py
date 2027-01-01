"""One list of changes to a CV on top of another, and which version goes with a job."""

from dataclasses import replace

import pytest

from landswell.cv.by_hand import relisted, reworded, taken_off
from landswell.cv.changes import Change, key_of, key_of_own
from landswell.cv.document import Cv, compose
from landswell.cv.layers import at_home, carried, lines_said, seen_from, together, with_changes
from landswell.cv.starts import best_for
from landswell.db.models import CvVersion, JobRequirements, Profile
from landswell.profile.store import ProfileParts
from tests.matching_helpers import TODAY
from tests.tailor_helpers import (
    BUSES,
    FEED,
    KUURA,
    LOIMU,
    MAP,
    NIGHTLY,
    PIPELINES,
    REPORTS,
    SEARCH,
    SKILLS,
    mira,
    mira_parts,
)

CHOIR = {"heading": "Interests", "lines": ["Sings in a choir"], "on_cv": True}
WARMER = "Run the 40 pipelines that fill the sales reports every night."
WARMEST = "Run the pipelines behind the sales reports, 40 a night."


def someone() -> tuple[Profile, ProfileParts]:
    return mira(own_sections=[CHOIR]), mira_parts(KUURA, LOIMU, MAP, FEED)


def says(profile: Profile, parts: ProfileParts, *changes: Change) -> Cv:
    return compose(profile, parts, changes, today=TODAY)


def texts(cv: Cv) -> list[str]:
    return [line.text for part in cv.sections for entry in part.entries for line in entry.lines]


def titles(cv: Cv) -> list[str]:
    return [entry.title for part in cv.sections for entry in part.entries]


def a_data_version() -> list[Change]:
    """Another headline, one line reworded and one gone, the other project first, and no choir."""
    profile, parts = someone()
    changes = reworded(profile, parts, [], "headline", "", "Data engineer, Airflow and dbt")
    changes = reworded(profile, parts, changes, "line", PIPELINES, WARMER)
    changes = reworded(profile, parts, changes, "line", REPORTS, "")
    changes = relisted(parts, changes, ["dbt", "Python", "Great Expectations"])
    changes = taken_off(profile, parts, changes, key_of_own("Interests"), out=True)
    changes = taken_off(profile, parts, changes, key_of(LOIMU), out=True)
    # It isn't on her CV otherwise.
    changes = taken_off(profile, parts, changes, key_of(FEED), out=False)
    return [
        *changes,
        Change("p", "projects", (MAP.title, FEED.title), (FEED.title, MAP.title), state="accepted"),
        Change(
            "o", "points", (PIPELINES, REPORTS, NIGHTLY), (NIGHTLY, PIPELINES, REPORTS),
            entry=key_of(KUURA), state="accepted",
        ),
    ]  # fmt: skip


def test_a_profile_takes_in_changes() -> None:
    profile, parts = someone()
    changes = a_data_version()

    begun = with_changes(profile, parts, changes)
    assert says(*begun) == says(profile, parts, *changes)
    cv = says(*begun)
    assert cv.headline.text == "Data engineer, Airflow and dbt"
    assert cv.skills == ("dbt", "Python", "Great Expectations")
    assert texts(cv)[:2] == [NIGHTLY, WARMER]
    assert titles(cv)[:3] == [KUURA.title, FEED.title, MAP.title]
    assert not cv.own_sections

    # Nobody's own rows changed.
    assert says(profile, parts) == says(*someone())
    assert KUURA.highlights == [PIPELINES, REPORTS, NIGHTLY]


def test_what_nobody_accepted_changes_nothing() -> None:
    profile, parts = someone()
    for state in ("open", "skipped"):
        changes = [replace(change, state=state) for change in a_data_version()]
        assert with_changes(profile, parts, changes) == (profile, parts)


def test_two_lists_become_one() -> None:
    """What's changed on top of a version, seen from the profile."""
    profile, parts = someone()
    first = a_data_version()
    begun = with_changes(profile, parts, first)
    then = reworded(*begun, [], "headline", "", "Data engineer")
    then = reworded(*begun, then, "summary", "", "Six years of pipelines.")
    then = reworded(*begun, then, "line", WARMER, WARMEST)
    then = reworded(*begun, then, "line", BUSES, "")
    then = relisted(begun[1], then, ["Python", "Kafka", "dbt"])
    then = taken_off(*begun, then, key_of(LOIMU), out=False)
    then = taken_off(*begun, then, key_of(FEED), out=True)
    then.append(
        Change("o", "points", (NIGHTLY, WARMER), (WARMER, NIGHTLY), key_of(KUURA), state="accepted")
    )

    both = together(first, then)
    now = says(profile, parts, *both)
    assert now == says(*begun, *then)
    assert now.skills == ("Python", "Kafka", "dbt")
    assert texts(now)[:2] == [WARMEST, NIGHTLY]
    assert SEARCH in texts(now) and BUSES not in texts(now)
    # It says "Data engineer" on the profile, too.
    assert "headline" not in {change.kind for change in both}
    # What's new on the profile later gets its place, in spite of the list.
    parts = replace(parts, skills=mira_parts(skills=[*SKILLS, "Terraform"]).skills)
    assert says(profile, parts, *both).skills == ("Python", "Kafka", "dbt", "Terraform")


def test_changes_for_a_job_follow_their_line() -> None:
    """From the profile to a version, where the line has other words, and back."""
    lines = lines_said(a_data_version())
    asked = Change("l", "line", (PIPELINES,), (WARMEST,))
    gone = Change("g", "line", (REPORTS,), ("Talks to the sales team.",))
    order = Change("o", "points", (PIPELINES, NIGHTLY), (NIGHTLY, PIPELINES), key_of(KUURA))
    there = carried([asked, gone, order], {}, lines)
    assert [change.was for change in there] == [WARMER, REPORTS, WARMER]
    assert there[2].after == (NIGHTLY, WARMER)
    assert carried(there, lines, {}) == [asked, gone, order]


def test_what_a_suggestion_is_compared_with() -> None:
    profile, parts = someone()
    begun = with_changes(profile, parts, a_data_version())
    title = Change("h", "headline", ("Data engineer",), ("Data engineer for shops",))
    assert seen_from(title, *begun).was == "Data engineer, Airflow and dbt"
    skills = Change(
        "s", "skills", tuple(SKILLS), ("Python", *(it for it in SKILLS if it != "Python"))
    )
    now = seen_from(skills, *begun)
    assert (now.before, now.after) == (
        ("dbt", "Python", "Great Expectations"), ("Python", "dbt", "Great Expectations"),
    )  # fmt: skip
    points = Change("o", "points", (WARMER, NIGHTLY), (WARMER, NIGHTLY), key_of(KUURA))
    now = seen_from(points, *begun)
    assert (now.before, now.after) == ((NIGHTLY, WARMER), (WARMER, NIGHTLY))


def test_nobody_is_asked_about_what_it_says_already() -> None:
    profile, parts = someone()
    asked = [
        Change("h", "headline", ("Developer",), (str(profile.headline),)),
        Change("s", "skills", tuple(reversed(SKILLS)), tuple(SKILLS)),
        Change("p", "projects", (FEED.title, MAP.title), (MAP.title, FEED.title)),
        Change("o", "points", (REPORTS, PIPELINES), (PIPELINES, REPORTS), key_of(KUURA)),
    ]
    assert compose(profile, parts, asked, marked=True, today=TODAY).changes == []
    # What they said yes to can still be undone.
    settled = [replace(change, state="accepted") for change in asked]
    assert len(compose(profile, parts, settled, marked=True, today=TODAY).changes) == 4


def test_another_date_on_the_profile_changes_no_version() -> None:
    profile, parts = someone()
    changes = a_data_version()
    corrected = [
        type(item)(
            kind=item.kind, title=item.title, organization=item.organization,
            start_date="2020-01" if item in (KUURA, LOIMU) else item.start_date,
            end_date=item.end_date, highlights=item.highlights,
        )
        for item in parts.items
    ]  # fmt: skip
    parts = replace(parts, items=corrected)

    cv = says(profile, parts, *at_home(changes, profile, parts))
    assert LOIMU.title not in titles(cv)
    assert texts(cv)[0] == NIGHTLY
    # With two that look the same, nobody can tell which one it was.
    another = type(LOIMU)(kind="experience", title=LOIMU.title, highlights=[])
    twice = replace(parts, items=[*corrected, another])
    assert LOIMU.title in titles(says(profile, twice, *at_home(changes, profile, twice)))


# Which version goes with a job


def version(name: str, *roles: str) -> CvVersion:
    return CvVersion(name=name, roles=list(roles), changes=[])


BACKEND = version("Backend", "backend")
DATA = version("Data", "data_engineering", "data_science", "analytics")
PIPES = version("Pipelines", "data_engineering")
OTHER = version("For a friend")


@pytest.mark.parametrize(
    ("work", "expected"),
    [
        (("data_engineering",), PIPES),
        (("analytics",), DATA),
        (("backend",), BACKEND),
        # "Software Developer" says backend too, and a data version is for something else.
        (("software",), BACKEND),
        (("backend", "data_engineering"), BACKEND),
        # Close isn't enough: nobody could tell why it came up.
        (("ml",), None),
        (("cloud",), None),
        ((), None),
    ],
)
def test_the_version_for_this_kind_of_work(work: tuple[str, ...], expected: object) -> None:
    assert best_for([OTHER, DATA, PIPES, BACKEND], work) is expected


def test_a_job_that_nobody_has_read_yet() -> None:
    from landswell.cv.starts import work_of
    from landswell.db.models import Job

    job = Job(title="Data Engineer")
    assert work_of(job, None) == ("data_engineering",)
    assert work_of(job, JobRequirements(roles=["backend"])) == ("backend",)
