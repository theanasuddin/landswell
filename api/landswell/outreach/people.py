"""Whom someone can write to: the people an ad names, those they'll meet or have met, and those
they've written down themselves. None of this ever goes to a model."""

import re
import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.db.models import (
    Application,
    ApplicationText,
    EmployerPerson,
    Interview,
    Job,
    JobRequirements,
)
from landswell.reading.applying import sentences_in
from landswell.reading.blocks import parse_blocks
from landswell.reading.people import first_address
from landswell.sources.text import fold

# "own" is someone they've written down, "ad" and "interview" say where else a name is from.
Source = Literal["own", "ad", "interview"]
MOST_PEOPLE = 20


class NoSuchPerson(Exception):
    """There's none with this ID, or it's someone else's."""


class TooManyPeople(Exception):
    """One employer has room for MOST_PEOPLE."""


@dataclass(frozen=True)
class Person:
    source: Source
    name: str | None = None
    role: str | None = None
    email: str | None = None
    phone: str | None = None
    note: str | None = None
    # Only for those they've written down.
    id: uuid.UUID | None = None
    # Whether the ad names them, and whether it wants applications sent to this address.
    is_in_the_ad: bool = False
    takes_applications: bool = False


def _is_the_same(one: Person, other: Person) -> bool:
    if one.email and other.email:
        return one.email.lower() == other.email.lower()
    return bool(one.name and other.name) and fold(one.name or "") == fold(other.name or "")


def _both(one: Person, other: Person) -> Person:
    """What the first says counts, and the second fills the gaps."""
    return Person(
        one.source,
        one.name or other.name,
        one.role or other.role,
        one.email or other.email,
        one.phone or other.phone,
        one.note or other.note,
        one.id or other.id,
        one.is_in_the_ad or other.is_in_the_ad,
        one.takes_applications or other.takes_applications,
    )


def put_together(*groups: Iterable[Person]) -> tuple[Person, ...]:
    """Everybody once. Those of an earlier group come first."""
    found: list[Person] = []
    for person in (each for group in groups for each in group):
        at = next((i for i, each in enumerate(found) if _is_the_same(each, person)), None)
        if at is None:
            found.append(person)
        else:
            found[at] = _both(found[at], person)
    return tuple(found)


def in_the_ad(job: Job, needs: JobRequirements | None) -> list[Person]:
    """The people to ask, and the address that applications go to, when there is one."""
    said = [
        Person(
            "ad",
            each.get("name"),
            each.get("role"),
            each.get("email"),
            each.get("phone"),
            is_in_the_ad=True,
        )
        for each in (needs.contacts if needs else ())
    ]
    if (address := applications_go_to(job.description_html)) is None:
        return said
    to = Person("ad", email=address, is_in_the_ad=True, takes_applications=True)
    return list(put_together(said, [to]))


_SENDS = re.compile(
    r"\b(?:send|submit|e-?mail|forward|apply|lähetä\w*|toimita\w*|lähettämällä|skicka\w*|"
    r"sende\w*|schick\w*)\b",
    re.I,
)
_WHAT = re.compile(
    r"\b(?:applications?|apply|cv|resumes?|résumés?|cover letters?|documents|hakemu\w+|"
    r"ansökan|bewerbung\w*|unterlagen)\b",
    re.I,
)
# "If you need help with the form, write to ..."
_FOR_HELP = re.compile(r"\b(?:accommodat\w+|accessib\w+|disabilit\w+|questions?|help with)\b", re.I)


def applications_go_to(html: str) -> str | None:
    """The address in "Send your CV and letter to jobs@example.com"."""
    for said in sentences_in(parse_blocks(html)):
        text = said.text
        if (
            said.about_applying
            and (address := first_address(text))
            and _SENDS.search(text)
            and _WHAT.search(text)
            and not _FOR_HELP.search(text)
        ):
            return address
    return None


def at_interviews(interviews: Sequence[Interview]) -> list[Person]:
    """ "Petra Salo, team lead" from an invitation, the last talk first."""
    found: list[Person] = []
    for talk in sorted(interviews, key=lambda each: each.held_on, reverse=True):
        for said in talk.people:
            name, _, role = (part.strip() for part in said.partition(","))
            if name:
                found.append(Person("interview", name, role or None))
    return found


# Those they've written down


async def written_down(
    session: AsyncSession, user_id: uuid.UUID, employer_key: str
) -> list[Person]:
    rows = await session.scalars(
        select(EmployerPerson)
        .where(EmployerPerson.user_id == user_id, EmployerPerson.employer_key == employer_key)
        .order_by(EmployerPerson.created_at, EmployerPerson.id)
    )
    return [as_person(row) for row in rows]


def as_person(row: EmployerPerson) -> Person:
    return Person("own", row.name, row.role, row.email, row.phone, row.note, row.id)


async def add(
    session: AsyncSession, user_id: uuid.UUID, employer_key: str, person: Person
) -> EmployerPerson:
    """Write someone down. Whoever is there already gets what's new."""
    there = await written_down(session, user_id, employer_key)
    if same := next((each for each in there if _is_the_same(each, person)), None):
        assert same.id is not None
        return await change(session, user_id, same.id, _both(person, same))
    if len(there) >= MOST_PEOPLE:
        raise TooManyPeople
    row = EmployerPerson(user_id=user_id, employer_key=employer_key)
    _put(row, person)
    session.add(row)
    await session.flush()
    return row


async def remember(
    session: AsyncSession, user_id: uuid.UUID, employer_key: str, person: Person
) -> None:
    """Somebody they've written to is worth keeping, as long as there's room."""
    try:
        await add(session, user_id, employer_key, person)
    except TooManyPeople:
        return


async def wrote_on(session: AsyncSession, user_id: uuid.UUID) -> dict[str, datetime]:
    """When they last wrote to each address."""
    address = func.lower(ApplicationText.recipient["email"].astext)
    rows = await session.execute(
        select(address, func.max(ApplicationText.sent_at))
        .join(Application, Application.id == ApplicationText.application_id)
        .where(
            Application.user_id == user_id,
            ApplicationText.sent_at.is_not(None),
            address.is_not(None),
        )
        .group_by(address)
    )
    return {email: at for email, at in rows if at}


async def change(
    session: AsyncSession, user_id: uuid.UUID, person_id: uuid.UUID, person: Person
) -> EmployerPerson:
    row = await _find(session, user_id, person_id)
    _put(row, person)
    row.updated_at = func.now()  # type: ignore[assignment]
    await session.flush()
    return row


def _put(row: EmployerPerson, person: Person) -> None:
    row.name, row.role, row.email = person.name, person.role, person.email
    row.phone, row.note = person.phone, person.note


async def forget(session: AsyncSession, user_id: uuid.UUID, person_id: uuid.UUID) -> None:
    await session.delete(await _find(session, user_id, person_id))


async def _find(session: AsyncSession, user_id: uuid.UUID, person_id: uuid.UUID) -> EmployerPerson:
    row = await session.get(EmployerPerson, person_id)
    if row is None or row.user_id != user_id:
        raise NoSuchPerson
    return row
