"""What's in a form."""

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict

# A line, a box for more than that, or something to pick
Kind = Literal["line", "long", "choice"]
Room = Literal["required", "optional"]

# A question with its explanation has to fit into one of ours.
MOST_ASKED = 1_000
MOST_FIELDS = 60
MOST_OPTIONS = 12
# A single line in a form rarely takes more.
A_LINE = 255


class Field(BaseModel):
    model_config = ConfigDict(frozen=True)

    asked: str
    # What stands under it: "Share a link to your page."
    hint: str = ""
    kind: Kind = "line"
    # None when the form doesn't say.
    required: bool | None = None
    max_chars: int | None = None
    # What there is to pick from, or the first few of it
    options: tuple[str, ...] = ()

    @property
    def question(self) -> str:
        """All there is to read before answering."""
        if not self.hint:
            return self.asked
        ends = "" if re.search(r"[.?!:)]$", self.asked) else "."
        return f"{self.asked}{ends} {self.hint}"[:MOST_ASKED]


class Form(BaseModel):
    """Without the files in `fields`, because they have places of their own."""

    model_config = ConfigDict(frozen=True)

    fields: tuple[Field, ...] = ()
    cv: Room | None = None
    letter: Room | None = None
    # Other files that it has a place for: "Portfolio"
    files: tuple[str, ...] = ()
    # Where it says that it wants no text from a machine
    by_hand: str | None = None

    def __bool__(self) -> bool:
        return bool(self.fields or self.cv or self.letter or self.files)
