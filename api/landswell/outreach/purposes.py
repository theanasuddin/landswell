"""What people write to an employer for, and when each of these emails is worth writing."""

from collections.abc import Mapping
from typing import Literal, get_args

Purpose = Literal[
    "question", "application", "note", "follow_up", "invitation", "thanks", "feedback",
    "withdraw", "other",
]  # fmt: skip
PURPOSES: tuple[Purpose, ...] = get_args(Purpose)

# An email about a day and a time, or one that takes an application back, says the same whoever
# writes it. In the others a model can add what only this person has done.
FOR_A_MODEL: frozenset[Purpose] = frozenset(
    {"question", "application", "note", "follow_up", "thanks", "other"}
)
# These say nothing until the person has.
TAKES_WORDS: frozenset[Purpose] = frozenset({"question", "other"})

# After how many days it's time to look for an answer. An invitation and a goodbye need none.
ANSWER_IN: Mapping[Purpose, int] = {
    "question": 3, "application": 14, "note": 10, "follow_up": 7, "thanks": 7, "feedback": 7,
    "other": 5,
}  # fmt: skip
