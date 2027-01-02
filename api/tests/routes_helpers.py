"""All routes as the API describes them, with something to send to each, and someone who has
something in every table."""

import re
import uuid
from typing import Any

from fastapi import FastAPI
from sqlalchemy import select

from landswell.db.models import (
    AgentRun,
    Application,
    ApplicationEvent,
    ApplicationText,
    Attachment,
    CvVersion,
    Document,
    EmployerNote,
    EmployerPerson,
    EmployerSource,
    Interview,
    InterviewQuestion,
    InterviewTry,
    Job,
    SavedSearch,
    Sheet,
    WritingSample,
)
from landswell.demo import DEMO_PERSON
from landswell.demo.stage import set_the_stage
from landswell.main import create_app
from tests.everything_helpers import A_DAY, fill_the_rest

Operation = tuple[str, str, dict[str, Any]]


def _description() -> dict[str, Any]:
    return create_app().openapi()


API = _description()
OPERATIONS: list[Operation] = [
    (method.upper(), path, about)
    for path, methods in API["paths"].items()
    for method, about in methods.items()
]
# Words that have to look like something, by their pattern or by their name.
BY_PATTERN = {
    "^[a-z]{2}$": "en",
    "^[0-9a-f]{12}$": "0123456789ab",
    r"^/\S*$": "/",
    r"^in-[0-9a-f-]{36}\.pdf$": f"in-{uuid.uuid4()}.pdf",
}
BY_NAME = {
    "role": "backend",
    "roles": ["backend"],
    "what": "Example Oy",
    "url": "https://example.com/boats",
    "email": "boats@example.com",
    "timezone": "Europe/Helsinki",
    "at": "09:30",
    "phone": "+358 40 123 4567",
    "links": ["https://example.com"],
    "start_date": "2025-06",
    "end_date": "2026-06",
    "issued_on": "2026-06",
}
# No row has a number as large as this, and Postgres can't even ask for it.
HUGE = 2**70


def example(
    schema: dict[str, Any], said: str = "a", *, every: bool = False, number: int | None = None
) -> Any:
    """The smallest thing that fits a description, or one with `every` part filled in."""
    while "$ref" in schema:
        schema = API["components"]["schemas"][schema["$ref"].rpartition("/")[2]]
    if "const" in schema or "enum" in schema:
        return schema.get("const", schema.get("enum", [None])[0])
    if choices := schema.get("anyOf") or schema.get("oneOf") or schema.get("allOf"):
        return example(choices[0], said, every=every, number=number)
    match schema.get("type"):
        case "object":
            asked, parts = schema.get("required", []), schema.get("properties", {})
            return {
                name: BY_NAME.get(name) or example(part, said, every=every, number=number)
                for name, part in parts.items()
                if every or name in asked
            }
        case "array":
            one = example(schema.get("items", {}), said, every=every, number=number)
            return [one] * schema.get("minItems", int(every))
        case "integer" | "number":
            return number or schema.get("minimum", 1)
        case "boolean":
            return False
        case "string":
            if schema.get("pattern"):
                return BY_PATTERN[schema["pattern"]]
            shapes = {"uuid": str(uuid.uuid4()), "date": "2027-01-04"}
            long_enough = said * (schema.get("minLength", 1) // len(said) + 1)
            return shapes.get(schema.get("format", ""), long_enough[: schema.get("maxLength")])
    return None


def body_of(about: dict[str, Any], said: str = "a") -> dict[str, Any]:
    """What to send along, as httpx takes it."""
    content = about.get("requestBody", {}).get("content", {})
    if "application/json" in content:
        return {"json": example(content["application/json"]["schema"], said)}
    if "multipart/form-data" in content:
        parts = content["multipart/form-data"]["schema"]
        name = API["components"]["schemas"][parts["$ref"].rpartition("/")[2]]["required"][0]
        return {"files": {name: ("cv.pdf", b"%PDF-1.4", "application/pdf")}}
    return {}


def filled(path: str, ids: dict[str, Any]) -> str:
    """With a made-up id wherever there's none for it."""
    if path.startswith("/applications/"):
        # Notes on the board are numbered. Those on an employer have ids like everything else.
        ids = {"note_id": 1, **ids, **({"note_id": ids["event_id"]} if "event_id" in ids else {})}
    return re.sub(r"{(\w+)}", lambda found: str(ids.get(found[1], uuid.uuid4())), path)


async def ids_of_all(app: FastAPI) -> dict[str, Any]:
    """The ids of everything that Mira has, by what the routes call them. She's the demo's person,
    with something in every table."""
    async with app.state.sessionmaker() as session:
        await set_the_stage(session, A_DAY)
        await session.commit()
    await fill_the_rest(app, DEMO_PERSON)
    async with app.state.sessionmaker() as session:
        mine = {
            "document_id": Document.id,
            "attachment_id": Attachment.id,
            "sheet_id": Sheet.id,
            "application_id": Application.id,
            "interview_id": Interview.id,
            "question_id": InterviewQuestion.id,
            "try_id": InterviewTry.id,
            "text_id": ApplicationText.id,
            "person_id": EmployerPerson.id,
            "sample_id": WritingSample.id,
            "version_id": CvVersion.id,
            "chat_id": AgentRun.chat_id,
            "run_id": AgentRun.id,
            "search_id": SavedSearch.id,
            "source_id": EmployerSource.id,
            "note_id": EmployerNote.id,
            "event_id": ApplicationEvent.id,
            "job_id": Job.id,
        }
        ids = {name: await session.scalar(select(column).limit(1)) for name, column in mine.items()}
        added = select(Job.id).where(Job.added_by == DEMO_PERSON).limit(1)
        return {**ids, "job_id": await session.scalar(added), "number": 1, "key": "kaarnavene-labs"}
