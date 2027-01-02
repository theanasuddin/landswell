"""What can go wrong with letters, answers, CVs, interviews, samples of someone's writing and the
models they pick, in plain words."""

import math
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Any

from landswell.api.schemas import ErrorOut
from landswell.applications import board
from landswell.core.errors import ApiError
from landswell.core.outside import CannotOpen
from landswell.cv import versions
from landswell.cv.store import NoSuchChange, NoSuchVersion
from landswell.db.usage import DAILY_LIMITS, Action, LimitReached
from landswell.employers import service as employers
from landswell.employers.store import MOST_OWN_SOURCES
from landswell.interviews import speech
from landswell.interviews import store as preparing
from landswell.letters import store
from landswell.llm import connections, openrouter, own
from landswell.llm.fair import TAKES_A_MODEL, PartUsed
from landswell.llm.router import NobodyMay, NoModelAvailable
from landswell.outreach import people
from landswell.outreach import store as emails
from landswell.sheets import store as sheets
from landswell.voice import store as writing
from landswell.voice.writing import MOST_SAMPLES

_PROBLEMS: dict[type[Exception], tuple[int, str, str]] = {
    board.NoSuchApplication: (404, "not_found", "We couldn't find that application."),
    store.NoSuchText: (404, "not_found", "We couldn't find that text."),
    store.NoSuchSentence: (
        409,
        "changed",
        "The text has changed since this page showed it. Have another look.",
    ),
    NoSuchChange: (
        409,
        "changed",
        "Your CV has changed since this page showed it. Have another look.",
    ),
    NoSuchVersion: (404, "not_found", "We couldn't find that version of your CV."),
    versions.NameTaken: (
        409,
        "name_taken",
        "You have a version with this name. Give this one another.",
    ),
    versions.TooManyVersions: (
        409,
        "too_many_versions",
        f"There's room for {versions.MOST_VERSIONS} versions. Delete one you don't need.",
    ),
    versions.TooFewJobs: (
        409,
        "too_few_jobs",
        "Too few jobs of this kind are open right now to tell what they ask for.",
    ),
    store.AlreadySent: (
        409,
        "already_sent",
        "You've sent this one, so it stays the way it was. Write another.",
    ),
    emails.NothingToSay: (
        422,
        "nothing_to_say",
        "Write down what you'd like to ask or tell them first.",
    ),
    emails.TooManyEmails: (
        409,
        "too_many_emails",
        f"There's room for {emails.MOST_EMAILS} emails about one job. Delete one you don't need.",
    ),
    emails.NotSent: (409, "not_sent", "This one hasn't been sent."),
    people.NoSuchPerson: (404, "not_found", "We couldn't find them."),
    people.TooManyPeople: (
        409,
        "too_many_people",
        f"There's room for {people.MOST_PEOPLE} people at one employer. Delete one you don't need.",
    ),
    store.StillWriting: (409, "still_writing", "It's still being written. Give it a moment."),
    store.EmptyProfile: (
        409,
        "empty_profile",
        "Your profile has no work or projects to write about yet. Add some first.",
    ),
    store.InDoubt: (
        409,
        "in_doubt",
        "Some sentences say more than your profile. Settle those first.",
    ),
    store.TooManyQuestions: (
        409,
        "too_many_questions",
        f"There's room for {store.MAX_QUESTIONS} questions. Delete one you don't need.",
    ),
    store.NothingBefore: (409, "nothing_before", "There's no version before this one."),
    store.NothingBetter: (
        409,
        "nothing_better",
        "Nothing better came of it. Say what you'd like to change, or edit it yourself.",
    ),
    preparing.NoSuchQuestion: (404, "not_found", "We couldn't find that question."),
    preparing.NoSuchTry: (404, "not_found", "We couldn't find that answer."),
    preparing.StillPreparing: (
        409,
        "still_writing",
        "Your questions are being put together. Give it a moment.",
    ),
    preparing.TooManyQuestions: (
        409,
        "too_many_questions",
        f"There's room for {preparing.MAX_QUESTIONS} questions. Delete one you don't need.",
    ),
    speech.NotARecording: (
        422,
        "not_a_recording",
        "We couldn't read that recording. Try again, or type your answer.",
    ),
    speech.NothingHeard: (
        422,
        "nothing_heard",
        "We couldn't hear anyone. Is the right microphone on?",
    ),
    writing.NoSuchSample: (404, "not_found", "We couldn't find that text."),
    writing.TooManySamples: (
        409,
        "too_many_texts",
        f"There's room for {MOST_SAMPLES} texts. More don't tell us anything new, so delete one "
        "first.",
    ),
    writing.NotInEnglish: (
        422,
        "not_in_english",
        "This isn't in English. Letters are written in English, so only texts in English can "
        "tell how you write.",
    ),
    writing.TooLittleText: (
        422,
        "too_little_text",
        "There are hardly any whole sentences in this. A letter, a long email or a page of a "
        "blog works well.",
    ),
    employers.AlreadyReading: (
        409,
        "still_reading",
        "Someone is reading up on them right now. The notes will be here in a minute.",
    ),
    employers.MadeUp: (
        409,
        "made_up",
        "This employer only exists in the demo, so there's nothing to read about it.",
    ),
    employers.TooManySources: (
        409,
        "too_many_sources",
        f"There's room for {MOST_OWN_SOURCES} links and files. Delete one you don't need.",
    ),
    sheets.NoSuchSheet: (404, "not_found", "We couldn't find that document. It may be deleted."),
    sheets.WrongKind: (422, "another_kind", "This belongs in another kind of document."),
    sheets.TooManySheets: (
        409,
        "too_many_documents",
        f"There's room for {sheets.MOST_SHEETS} of these. Delete one you don't need.",
    ),
    NoModelAvailable: (
        503,
        "models_busy",
        "The free models are busy right now. Try again in a few minutes.",
    ),
    NobodyMay: (
        409,
        "nobody_may",
        "You've ruled out every company that could do this. Allow one in the settings, under "
        "Models.",
    ),
    own.NoSuchModel: (404, "not_found", "That model isn't on the list any more. Pick another."),
    own.NotConnected: (
        409,
        "not_connected",
        "That one takes an account of your own. Connect it first.",
    ),
    connections.TooMany: (
        409,
        "too_many_connections",
        f"There's room for {connections.MOST} accounts. Remove one you don't need.",
    ),
    openrouter.NotAccepted: (
        409,
        "not_accepted",
        "OpenRouter didn't accept this. Connect your account again.",
    ),
    openrouter.OutOfReach: (
        503,
        "openrouter_down",
        "OpenRouter isn't answering right now. Try again in a few minutes.",
    ),
}
_LIMITS: dict[Action, str] = {
    "run_agent": "You've used today's {limit} questions to the agent. Try again tomorrow.",
    "explain_match": "You've had {limit} matches explained today. Try again tomorrow.",
    "write_letter": "You've had today's {limit} letters. Try again tomorrow, or write it yourself.",
    "watch_letter": "You've watched {limit} recordings today. Come back tomorrow.",
    "write_answer": "You've had today's {limit} answers. Try again tomorrow, or write it yourself.",
    "write_email": "You've had today's {limit} emails. Try again tomorrow, or use the plain one.",
    "write_sentence": "You've had {limit} sentences written again today. Edit this one yourself.",
    "suggest_cv": "You've had suggestions for {limit} CVs today. Try again tomorrow.",
    "prepare_interview": "You've had questions for {limit} interviews today. Try again tomorrow.",
    "practise_answer": "You've practised {limit} answers today. That's plenty, get some sleep.",
    "read_up": "You've had {limit} employers or pages read today. Try again tomorrow.",
    "hear_answer": "That was recording number {limit} today. You can still type your answers.",
}

type Responses = dict[int | str, dict[str, Any]]

NONE: Responses = {404: {"model": ErrorOut, "description": "There's no such thing"}}
NOT_NOW: Responses = {409: {"model": ErrorOut, "description": "Not in the state it's in"}}
LIMIT: Responses = {429: {"model": ErrorOut, "description": "Today's are used up"}}


def used_up(exc: LimitReached) -> ApiError:
    """What to say when somebody has had all they get for now."""
    if not isinstance(exc, PartUsed) or exc.part.back_at is None:
        said = _LIMITS[exc.action].format(limit=DAILY_LIMITS[exc.action])
        return ApiError(429, "daily_limit", said)
    wait = max((exc.part.back_at - datetime.now(UTC)).total_seconds(), 60)
    hours = math.ceil(wait / 3600)
    when = f"about {hours} hours" if hours > 1 else "about an hour"
    said = (
        f"{exc.part.people} people share the free models, and you've had your part for now. "
        f"There's more for you in {when}."
    )
    if TAKES_A_MODEL[exc.action]:
        said += " With a model of your own, from Settings, you don't have to wait."
    return ApiError(429, "part_used", said, retry_after=wait)


@contextmanager
def in_plain_words() -> Iterator[None]:
    try:
        yield
    except LimitReached as exc:
        raise used_up(exc) from exc
    except (CannotOpen, employers.NothingToRead) as exc:
        # These say themselves what's wrong.
        raise ApiError(422, "cannot_read", str(exc)) from exc
    except tuple(_PROBLEMS) as exc:
        if isinstance(exc, NoModelAvailable) and exc.instead:
            said = f"{exc.instead} Nobody else could take over just now."
            raise ApiError(503, "models_busy", said) from exc
        raise ApiError(*_PROBLEMS[type(exc)]) from exc
