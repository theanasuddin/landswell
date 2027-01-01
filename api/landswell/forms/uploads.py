"""The places that a form has for files."""

import re

from landswell.forms.shapes import Room
from landswell.reading.applying import LETTER

CV = re.compile(
    r"\b(?:cv(?:[:\u2019']?\w{0,2})?|r[eé]sum[eé]|curriculum vitae|ansioluettelo\w*|"
    r"meritförteckning|lebenslauf)\b",
    re.I,
)
A_LETTER = re.compile(rf"\b(?:{LETTER})\b", re.I)
_LONGEST = 200


class Uploads:
    def __init__(self) -> None:
        self.cv: Room | None = None
        self.letter: Room | None = None
        self.others: list[str] = []

    @staticmethod
    def takes(label: str) -> bool:
        """Whether a field is for the CV or the letter: "Upload CV". A question about them isn't."""
        about = CV.search(label) or A_LETTER.search(label)
        return about is not None and len(label.split()) <= 4 and not label.endswith("?")

    def add(self, label: str, *, required: bool | None) -> None:
        room: Room = "required" if required else "optional"
        if CV.search(label) and self.cv is None:
            self.cv = room
            # "CV and cover letter", in one file
            if A_LETTER.search(label):
                self.letter = self.letter or room
        elif A_LETTER.search(label):
            self.letter = self.letter or room
        elif label and label not in self.others and not CV.search(label):
            self.others.append(label[:_LONGEST])
