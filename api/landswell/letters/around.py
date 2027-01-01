"""What people put on the page around a letter's text: a subject line of their own, whom it's
addressed to, a paragraph of their own, and a list of what goes along.

No model reads any of it. So a salary request or a first day can stand there, which our drafts
leave to the person.
"""

from collections.abc import Mapping
from typing import Annotated, Any

from pydantic import AfterValidator, BaseModel, StringConstraints

from landswell.letters.text import lines_of

MOST_LINES_OF_ADDRESS = 5


def _one_line(said: str) -> str:
    return " ".join(said.split())


def _an_address(lines: list[str]) -> list[str]:
    lines = [line for each in lines if (line := _one_line(each))]
    if len(lines) > MOST_LINES_OF_ADDRESS:
        raise ValueError(f"An address has at most {MOST_LINES_OF_ADDRESS} lines here")
    return lines


class Around(BaseModel):
    subject: Annotated[
        str, StringConstraints(max_length=160, strip_whitespace=True), AfterValidator(_one_line)
    ] = ""
    # The employer and the place, unless there's something here.
    address: Annotated[
        list[Annotated[str, StringConstraints(max_length=100)]], AfterValidator(_an_address)
    ] = []
    own: Annotated[str, StringConstraints(max_length=1_500, strip_whitespace=True)] = ""
    # Whether it lists the documents that go along with it.
    lists_files: bool = False

    def __bool__(self) -> bool:
        return bool(self.subject or self.address or self.own or self.lists_files)


def around(stored: Mapping[str, Any] | None) -> Around:
    return Around.model_validate(stored or {})


def with_own(body: str, own: str) -> str:
    """The letter with their own paragraph in front of "Kind regards"."""
    if not own or not body:
        return body
    closing = next((line.sentences[0] for line in lines_of(body) if line.kind == "closing"), None)
    if closing is None:
        return f"{body.rstrip()}\n\n{own}"
    before, _, after = body.rpartition(closing)
    return f"{before.rstrip()}\n\n{own}\n\n{closing}{after}"
