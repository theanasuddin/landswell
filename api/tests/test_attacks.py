"""What somebody who means no good could try.

These tests go by the API's own description, so a new route is in them without anyone having to
think of it. Links into a server's own network are in test_outside.py, and hidden instructions to
the models in test_hidden_instructions.py.
"""

import json
from typing import Any
from urllib.parse import urlencode

import httpx
import pytest
import respx
from fastapi import FastAPI

from landswell.account.export import everything_about
from landswell.demo import DEMO_PERSON
from tests.conftest import TokenFactory, auth
from tests.jobs_helpers import an_ad
from tests.routes_helpers import HUGE, OPERATIONS, body_of, example, filled, ids_of_all

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("db")]

FOR_EVERYONE = {
    ("GET", "/health"),
    ("GET", "/health/db"),
    ("GET", "/health/scheduler"),
    ("GET", "/health/emails"),
    # How many jobs and employers there are, for the front page.
    ("GET", "/numbers"),
    # What the open jobs ask for, for the page about skills.
    ("GET", "/numbers/skills"),
    # Whether everything runs, without saying who uses it.
    ("GET", "/status"),
    ("POST", "/demo"),
    # Sends a new link to the address that was invited, and never says whether there is one.
    ("POST", "/invitations/renew"),
    # Whoever has the link from an email may stop them.
    ("GET", "/emails/off/{token}"),
    ("PUT", "/emails/off/{token}"),
    ("POST", "/emails/stop/{token}"),
    ("GET", "/emails/stop/{token}"),
}


async def test_nobody_gets_in_without_a_token(client: httpx.AsyncClient) -> None:
    open_to_all: set[tuple[str, str]] = set()
    for method, path, about in OPERATIONS:
        address = filled(path, {})
        for headers in ({}, auth("nonsense"), auth("demo_nonsense")):
            if (method, path) in FOR_EVERYONE:
                continue
            response = await client.request(method, address, headers=headers, **body_of(about))
            if response.status_code != 401:
                open_to_all.add((method, path))
    assert open_to_all == set()


@pytest.fixture
async def theirs(app: FastAPI) -> dict[str, Any]:
    return await ids_of_all(app)


async def test_nobody_reaches_what_someone_else_has(
    app: FastAPI, client: httpx.AsyncClient, theirs: dict[str, Any], make_token: TokenFactory
) -> None:
    async with app.state.sessionmaker() as session:
        before = await everything_about(session, DEMO_PERSON)
    stranger = auth(make_token())
    answers: dict[tuple[str, str], int] = {}
    for method, path, about in OPERATIONS:
        if "_id}" in path:
            response = await client.request(
                method, filled(path, theirs), headers=stranger, **body_of(about)
            )
            answers[method, path] = response.status_code
    # Taking something off one's own list is fine whether or not it was on it, and so is answering a
    # question that nobody asked.
    harmless = {
        ("PUT", "/models/errands/{errand_id}"),
        ("DELETE", "/jobs/{job_id}/feedback"),
        ("DELETE", "/jobs/{job_id}/saved"),
        ("DELETE", "/agent/chats/{chat_id}"),
    }
    assert {operation for operation, status in answers.items() if status != 404} == harmless
    async with app.state.sessionmaker() as session:
        after = await everything_about(session, DEMO_PERSON)
    assert {**after, "made_at": None} == {**before, "made_at": None}


async def test_ids_of_someone_else_are_no_use_inside_a_request(
    app: FastAPI, client: httpx.AsyncClient, theirs: dict[str, Any], make_token: TokenFactory
) -> None:
    """A stranger with a job of their own tells the routes to use Mira's things for it."""
    stranger = auth(make_token())
    ad = an_ad("Sailor", "Example Oy", "You sail our boats between the islands. " * 10)
    job = (await client.post("/jobs", json=ad, headers=stranger)).json()["id"]
    saved = (await client.put(f"/jobs/{job}/saved", headers=stranger)).json()
    own = f"/applications/{saved['id']}"
    hers = {name: str(theirs[name]) for name in ("application_id", "version_id", "attachment_id")}
    tries: list[tuple[str, str, dict[str, Any]]] = [
        ("POST", "/sheets", {"kind": "references", "application": hers["application_id"]}),
        ("POST", "/cv-versions", {"name": "Boats", "application": hers["application_id"]}),
        ("PUT", f"{own}/cv/start", {"version": hers["version_id"]}),
        ("POST", "/design/preview", {"choices": {}, "application": hers["application_id"]}),
        ("POST", "/design/preview", {"choices": {}, "version": hers["version_id"]}),
        ("POST", "/design/reading", {"application": hers["application_id"]}),
        ("POST", "/design/reading", {"version": hers["version_id"]}),
        ("POST", "/agent/runs", {"goal": "Go on", "chat_id": str(theirs["chat_id"])}),
    ]
    for method, path, body in tries:
        response = await client.request(method, path, json=body, headers=stranger)
        assert response.status_code == 404, (method, path, body)
    # What goes along with an application can be gone by the time it's saved, so the pack only
    # leaves out what it can't find.
    pack = {"letter": False, "cv": False, "attachments": [hers["attachment_id"]]}
    response = await client.put(f"{own}/pack", json=pack, headers=stranger)
    assert hers["attachment_id"] not in response.text
    for kind in ("pdf", "zip"):
        response = await client.get(
            f"{own}/pack/{kind}", params={"only": hers["attachment_id"]}, headers=stranger
        )
        assert response.status_code in {404, 409, 422}, response.text[:200]


NOTHING_CAN_KEEP = "\0boats\ud800 \udca2and harbours"
OFTEN_TRIED = (
    "' or 1=1;-- <script>alert(1)</script> "
    "{{7*7}} ${7*7} %s%n \\input{/etc/passwd} \u202e\U0001f6a2"
)


@pytest.mark.parametrize("said", [NOTHING_CAN_KEEP, OFTEN_TRIED, "a number"])
async def test_strange_words_and_numbers_break_nothing(
    app: FastAPI, theirs: dict[str, Any], make_token: TokenFactory, said: str
) -> None:
    """Mira sends them to every route, in each place where a word or a number can stand."""
    headers = {**auth(make_token(DEMO_PERSON)), "Content-Type": "application/json"}
    number = HUGE if said == "a number" else None
    if number:
        theirs |= dict.fromkeys(("job_id", "search_id", "event_id", "number"), number)
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    answers: dict[tuple[str, str], int] = {}
    with respx.mock(assert_all_called=False) as net:
        net.route(host="test").pass_through()
        # Everyone else is out: models, job boards, the storage.
        net.route().respond(503)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            # What deletes things comes last, or there'd be nothing left for the others.
            for method, path, about in sorted(OPERATIONS, key=lambda each: each[0] == "DELETE"):
                if (method, path) in {("DELETE", "/me"), ("POST", "/demo")}:
                    continue
                asked = {
                    each["name"]: example(each["schema"], said, every=True, number=number)
                    for each in about.get("parameters", [])
                    if each["in"] == "query"
                }
                content = about.get("requestBody", {}).get("content", {}).get("application/json")
                body = content and example(content["schema"], said, every=True, number=number)
                response = await client.request(
                    method,
                    f"{filled(path, theirs)}?{urlencode(asked, errors='surrogatepass')}",
                    headers=headers,
                    content=body and json.dumps(body),
                )
                answers[method, path] = response.status_code
    assert {operation for operation, status in answers.items() if status == 500} == set()
    # Most of them got past the checks of what's in a request.
    assert list(answers.values()).count(422) < len(answers) / 5


async def test_what_nothing_can_keep_is_left_out_and_the_rest_stays(
    client: httpx.AsyncClient, make_token: TokenFactory
) -> None:
    headers = {**auth(make_token()), "Content-Type": "application/json"}
    # JSON writes an emoji as two halves, and here's one that lost its other half.
    text = r"I \\u0000 sail\ud800 \ud83d\udea2 boats\u0000, \\\\ and \\n"
    said = '{"stories": [{"topic": "other", "text": "' + text + '"}]}'
    response = await client.put("/profile/stories", headers=headers, content=said)
    assert response.status_code == 200, response.text
    kept = response.json()["stories"][0]["text"]
    assert kept == "I \\u0000 sail \U0001f6a2 boats, \\\\ and \\n"


async def test_json_that_goes_too_deep_or_stops_halfway(
    client: httpx.AsyncClient, make_token: TokenFactory
) -> None:
    headers = {**auth(make_token()), "Content-Type": "application/json"}
    for body in ("[" * 100_000, '{"stories":' * 50_000, '{"stories": [{"text": "\\u0000', "\0", ""):
        response = await client.put("/profile/stories", headers=headers, content=body)
        assert response.status_code in {400, 422}, body[:20]
