"""Why someone's own model didn't answer, in words for the person whose account it is.

Everyone else's models are our concern: when one is busy, the next one takes over and nobody has
to know. An own model that stays silent may need something from the person, so they hear about it.
"""

import re
from typing import Literal

from landswell.llm.places import Place

Trouble = Literal[
    "no_credit", "limit", "disconnected", "nobody", "busy", "flagged", "slow", "failed",
    # On their own computer.
    "away", "not_running", "shut",
]  # fmt: skip

# At OpenRouter, which most people come to from our own button.
_WHY: dict[Trouble, str] = {
    "no_credit": "there's no credit left in your OpenRouter account",
    "limit": "the limit you've set for Landswell at OpenRouter is used up",
    "disconnected": "OpenRouter no longer accepts the key, so connect your account again",
    "nobody": "at the moment nobody offers it at OpenRouter without keeping what it reads",
    "busy": "it's getting too many questions right now",
    "flagged": "a safety check at OpenRouter stopped the question",
    "slow": "it took too long",
    "failed": "something went wrong at OpenRouter",
    "away": "nobody was there",
    "not_running": "it isn't running",
    "shut": "it turned us away",
}
# Anywhere else.
_WHY_THERE: dict[Trouble, str] = {
    "no_credit": "your account at {there} has no credit or no free use left",
    "limit": "a limit that you've set at {there} is used up",
    "disconnected": "{there} doesn't accept the key",
    "nobody": "{there} has no model of that name for your account",
    "busy": "{there} is getting too many questions right now",
    "flagged": "{there} turned the question down",
    "slow": "it took too long",
    "failed": "something went wrong at {there}",
    "away": "Landswell has to be open on the computer that has it",
    "not_running": "{there} isn't running",
    "shut": "{there} doesn't let this page in",
}
# What `landswell.llm.elsewhere` writes down when a question doesn't get to their computer.
NOBODY_CAME, NOT_RUNNING, SHUT = "Nobody came for it", "Nothing answers there", "No way in"
_HERE: dict[str, Trouble] = {NOBODY_CAME: "away", NOT_RUNNING: "not_running", SHUT: "shut"}
_CODES: dict[int, Trouble] = {401: "disconnected", 402: "no_credit", 404: "nobody", 429: "busy"}
# Few use the codes as they're meant. Anthropic says 400 when there's no credit left, and so does
# Google when the key is wrong.
_SIGNS: tuple[tuple[re.Pattern[str], Trouble], ...] = (
    (re.compile(r"insufficient[_ ](?:quota|balance|funds|credit)|credit balance|no credit|"
                r"exceeded your current quota|billing|payment required", re.I), "no_credit"),
    (re.compile(r"(?:invalid|incorrect|wrong|expired|missing)\s+(?:\w+\s+)?(?:api|access|bearer|"
                r"auth\w*)[ _-]?(?:key|token)|api[ _-]?key[\w ]*(?:not valid|invalid|expired)|"
                r"x-api-key|authentication", re.I), "disconnected"),
    (re.compile(r"model[^.]{0,80}(?:not found|n't exist|not exist|not available|no access|"
                r"have access)|access to (?:the )?model|(?:invalid|unknown|no such) model|"
                r"model_not_(?:found|supported)|not supported by any provider|DeploymentNotFound",
                re.I), "nobody"),
)  # fmt: skip


def trouble_with(status: str, error: str | None, *, elsewhere: bool = False) -> Trouble:
    """From what the log of model calls says about it."""
    said = error or ""
    if why := _HERE.get(said):
        return why
    code = int(match[0]) if (match := re.match(r"\d{3}(?=:)", said)) else 0
    if elsewhere and 400 <= code < 500:
        for sign, trouble in _SIGNS:
            if sign.search(said):
                return trouble
    if code in (402, 403) and re.search(r"\b(?:limit|budget)\b", said, re.IGNORECASE):
        return "limit"
    if code == 403 or (elsewhere and status == "refused" and not code):
        return "flagged"
    return _CODES.get(code, "slow" if status == "timeout" else "failed")


def in_words(title: str, trouble: Trouble, at: Place | None = None) -> str:
    """`at` is where it is, unless that's OpenRouter."""
    why = _WHY_THERE[trouble].format(there=at.name) if at else _WHY[trouble]
    return f"{title} didn't answer: {why}."
