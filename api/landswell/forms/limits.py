"""How long an answer may be, as forms say it: "max 500 characters", "0/1000", "300 words"."""

import re

# A word with the space after it. Finnish and German ones are longer, so this is on the safe side
# for English and close enough for a limit that nobody counts to the letter.
CHARS_A_WORD = 5.5
FEWEST, MOST = 20, 10_000

_NUMBER = r"(\d{1,3}(?:[ .,\u00a0\u202f]\d{3})+|\d{1,5})"
_CHARS = r"(?:characters?|chars?|symbols|merkki\w*|merkin|tecken|zeichen)"
_WORDS = r"(?:words?|sana\w*|ord|wörter\w*|worte\w*)"
_MOST = (
    r"(?:max(?:imum|imal|imalt|\.)?(?: of| length| limit)?|at most|up to|no more than|"
    r"not more than|(?:fewer|less) than|under|within|limit(?:ed)?(?: to| of)?|"
    r"enintään|korkeintaan|maksimissaan|maksimi(?:pituus)?|alle|högst|max antal|"
    r"höchstens|nicht mehr als|bis zu)"
)
_LEFT = (
    r"(?:left|remaining|max(?:imum|imal|imalt|\.)?|or (?:less|fewer)|limit|allowed|at most|"
    r"jäljellä|kvar|übrig|verbleibend\w*)"
)
# "At least 100 characters" is no limit for us.
_AT_LEAST = re.compile(
    r"\b(?:at least|min(?:imum|imi|imalt|destens|\.)?|no (?:less|fewer) than|more than|vähintään|"
    r"minst)\b\W*(?:of )?$",
    re.I,
)
_COUNTED = re.compile(rf"(?<![\d.,]){_NUMBER}\s*-?\s*(?:({_CHARS})|({_WORDS}))(?![\w])", re.I)
_OUT_OF = re.compile(
    rf"(?<![\d/])\d{{1,5}}\s*/\s*{_NUMBER}(?:\s*(?:({_CHARS})|({_WORDS})))?(?![\d/])", re.I
)
# What may stand around a limit in a line that says nothing else
_AROUND = re.compile(
    rf"\b(?:{_MOST}|{_LEFT}|{_CHARS}|{_WORDS}|please|answer|answers|your|you|have|can|should|be|"
    r"the|in|a|is|are|of|to|for|use|between|and|length|count|min|minimum|on|voit|käyttää|"
    r"vastaus\w*|du|har|noch|sie|haben)\b|[\d\s.,:;()\[\]/|*\u2013\u2014-]",
    re.I,
)


def limit_in(text: str) -> int | None:
    """The most characters that a text allows, if it says so. Words become characters."""
    limits = [
        _chars(number, in_words=bool(words))
        for match in _COUNTED.finditer(text)
        if not _AT_LEAST.search(text[: match.start()][-40:])
        for number, _, words in [match.groups()]
    ]
    limits += [
        _chars(number, in_words=bool(words))
        for match in _OUT_OF.finditer(text)
        for number, chars, words in [match.groups()]
        # "24/7" and "3/4" count something else.
        if chars or words or _as_number(number) >= 50
    ]
    fitting = [limit for limit in limits if FEWEST <= limit <= MOST]
    # "Between 100 and 500 characters"
    return max(fitting) if fitting else None


def only_a_limit(line: str) -> int | None:
    """The limit in a line under a box that says nothing else: "0/500", "Max. 300 words"."""
    limit = limit_in(line)
    if limit is None or len(line) > 80 or _AROUND.sub("", line).strip():
        return None
    return limit


def _chars(number: str, *, in_words: bool) -> int:
    count = _as_number(number)
    if not in_words:
        return count
    # "Describe yourself in 5 words" says it itself.
    return round(count * CHARS_A_WORD / 10) * 10 if count >= FEWEST / 2 else 0


def _as_number(number: str) -> int:
    return int(re.sub(r"\D", "", number))
