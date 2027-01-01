"""How far an application is, for an email to go by: when they applied, which talks there were,
and who writes."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta

from landswell.applications.board import Stage
from landswell.db.models import Application, Interview, Job, Profile
from landswell.documents.naming import for_anyone
from landswell.interviews.planned import DUE
from landswell.letters.claims import SO_FAR
from landswell.letters.text import as_people_say
from landswell.llm.grounding import Line

ATTACHED = Line("Their CV and letter are attached to this email.", SO_FAR)
ONLY_THE_CV = Line("Their CV is attached to this email.", SO_FAR)
# Nobody thanks for a talk after a month.
A_MONTH = timedelta(days=30)


@dataclass(frozen=True)
class Situation:
    today: date
    # "Backend Developer", without "(m/f/d)", and "Kaarnavene Labs"
    title: str
    company: str
    stage: Stage = "saved"
    outcome: str | None = None
    applied_on: date | None = None
    # When it came to the stage it's at.
    since: date | None = None
    # The next talk, and the last one there was.
    ahead: Interview | None = None
    behind: Interview | None = None
    # Who writes.
    name: str | None = None
    phone: str | None = None
    links: tuple[str, ...] = ()
    countries: tuple[str, ...] = ()
    # Whether it's an open application. The title is a kind of work then.
    unasked: bool = False

    @property
    def lines(self) -> tuple[Line, ...]:
        """What a model may say about it. Nobody that they've met is named here."""
        said: list[str] = []
        job = f"the {self.title} job at {self.company}"
        if self.unasked:
            sent = "haven't sent" if self.stage == "saved" else "sent"
            when = f" {on(self.applied_on, self.today)}" if self.applied_on else ""
            said.append(
                f"Nobody has advertised a job. They {sent} an open application "
                f"({self.title}) to {self.company}{' yet' if self.stage == 'saved' else when}."
            )
        elif self.stage == "saved":
            said.append(f"They haven't applied for {job} yet.")
        elif self.applied_on:
            said.append(f"They applied for {job} {on(self.applied_on, self.today)}.")
        else:
            said.append(f"They've applied for {job}.")
        if talk := self.behind:
            said.append(f"They had an interview ({talk.name}) {on(talk.held_on, self.today)}.")
        if talk := self.ahead:
            said.append(f"They have an interview ({talk.name}) {on(talk.held_on, self.today)}.")
        return tuple(Line(each, SO_FAR) for each in said)


def situation_of(
    application: Application,
    job: Job,
    profile: Profile,
    interviews: Sequence[Interview],
    today: date,
) -> Situation:
    talks = [each for each in interviews if each.kind not in DUE]
    behind = [each for each in talks if today - A_MONTH <= each.held_on <= today]
    ahead = [each for each in interviews if each.held_on >= today and each not in behind]
    return Situation(
        today=today,
        title=for_anyone(job.title),
        company=as_people_say(job.company_name),
        # One that's only made up for a check has no stage and no day.
        stage=application.stage or "saved",  # type: ignore[arg-type]
        outcome=application.outcome,
        applied_on=application.applied_on,
        since=application.moved_at.date() if application.moved_at else None,
        ahead=ahead[0] if ahead else None,
        behind=behind[-1] if behind else None,
        name=profile.full_name,
        phone=profile.phone,
        links=tuple(profile.links or ()),
        countries=tuple(job.countries or ()),
        unasked=job.unasked is not None,
    )


def on(day: date, today: date) -> str:
    """ "yesterday", "on Monday" for the last days, and "on 28 December" for others."""
    days = (day - today).days
    if near := {0: "today", -1: "yesterday", 1: "tomorrow"}.get(days):
        return near
    if -6 <= days < 0:
        return f"on {day:%A}"
    if 0 < days <= 6:
        return f"on {day:%A} {written(day, today)}"
    return f"on {written(day, today)}"


def written(day: date, today: date) -> str:
    """ "28 December", with its year when that isn't clear."""
    year = "" if abs((day - today).days) < 300 else f" {day.year}"
    return f"{day.day} {day:%B}{year}"
