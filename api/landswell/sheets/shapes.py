"""What stands in a document that someone makes here. The API and the database share these.

A list of references names other people, with how to reach them. So no model ever sees any of it.
"""

from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, Field, StringConstraints, TypeAdapter

from landswell.profile.shapes import Email, Highlight, Phone, ShortText, SkillName

SheetKind = Literal["references", "projects", "statement"]

MOST_PEOPLE = 8
MOST_PROJECTS = 12
MOST_TOOLS = 12
MOST_PARTS = 15
# A research plan can have ten pages.
MOST_OF_A_TEXT = 40_000


def _one_line(value: str) -> str:
    return " ".join(value.split())


class Referee(BaseModel):
    """Someone who speaks for them, if an employer asks."""

    name: Annotated[str, AfterValidator(_one_line), StringConstraints(min_length=1, max_length=120)]
    role: ShortText = None
    company: ShortText = None
    # "Led the team I worked in from 2022 to 2025"
    knows: Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)] = ""
    email: Email = None
    phone: Phone = None
    # Whether they said yes to being on it. That isn't on paper.
    agreed: bool = False


class References(BaseModel):
    kind: Literal["references"] = "references"
    people: Annotated[list[Referee], Field(max_length=MOST_PEOPLE)] = []


class ChosenProject(BaseModel):
    """A project or a job from their profile. What's written there counts, so a correction is on
    this sheet, too."""

    # From landswell.cv.changes.key_of, and what it was called, for when the key has changed.
    key: Annotated[str, Field(pattern=r"^[0-9a-f]{12}$")]
    name: Annotated[str, Field(min_length=1, max_length=200)]
    # What it is, for people who have never seen it.
    about: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1_000)] = ""
    # The points that aren't on this sheet.
    left_out: Annotated[list[Highlight], Field(max_length=25)] = []
    tools: Annotated[list[SkillName], Field(max_length=MOST_TOOLS)] = []


class Projects(BaseModel):
    kind: Literal["projects"] = "projects"
    chosen: Annotated[list[ChosenProject], Field(max_length=MOST_PROJECTS)] = []


class TextPart(BaseModel):
    heading: ShortText = None
    # An empty line ends a paragraph, and a hyphen begins a point.
    text: Annotated[str, StringConstraints(strip_whitespace=True, max_length=MOST_OF_A_TEXT)] = ""


class Statement(BaseModel):
    """A research plan, a personal statement, a short bio, or whatever else an employer wants."""

    kind: Literal["statement"] = "statement"
    parts: Annotated[list[TextPart], Field(max_length=MOST_PARTS)] = []


type Content = Annotated[References | Projects | Statement, Field(discriminator="kind")]
_CONTENT: TypeAdapter[References | Projects | Statement] = TypeAdapter(Content)


def content_from(stored: dict[str, Any]) -> References | Projects | Statement:
    return _CONTENT.validate_python(stored)


def is_empty(content: References | Projects | Statement) -> bool:
    """Whether there's nothing in it to send yet."""
    if isinstance(content, References):
        return not content.people
    if isinstance(content, Projects):
        return not content.chosen
    return not any(part.text for part in content.parts)
