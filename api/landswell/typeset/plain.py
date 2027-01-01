"""A CV, a letter or a text of their own as plain text, for forms that have a box for it instead
of a file."""

from collections.abc import Iterable

from landswell.cv.document import CvEntry
from landswell.typeset.design import Design
from landswell.typeset.paper import (
    CvPaper,
    CvPart,
    Filed,
    Languages,
    Own,
    SheetEntry,
    SheetPaper,
    Skills,
    Summary,
    parts_of,
)


def as_text(paper: Filed, design: Design) -> str:
    """With every point in one line, however long it is."""
    if isinstance(paper, SheetPaper):
        return "\n\n".join(filter(None, map(_on_a_sheet, paper.entries)))
    if not isinstance(paper, CvPaper):
        return paper.text
    ways = " | ".join(text for text, _ in paper.sender.ways)
    top = [paper.sender.name, paper.headline, ways, *paper.sender.links]
    blocks = ["\n".join(filter(None, top))]
    for part in parts_of(paper.cv, design):
        blocks.append("\n".join([part.heading.upper(), *_lines_of(part)]))
    return "\n\n".join(filter(None, blocks))


def _lines_of(part: CvPart) -> Iterable[str]:
    if isinstance(part, Summary):
        return (" ".join(lines) for lines in part.paragraphs)
    if isinstance(part, Skills):
        kinds = (f"{line.kind}: " if line.kind else "" for line in part.lines)
        names = (", ".join(line.names) for line in part.lines)
        return map("".join, zip(kinds, names, strict=True))
    if isinstance(part, Languages):
        return [", ".join(part.names)]
    lines = part.lines if isinstance(part, Own) else ()
    # What has points under it stands apart from the next.
    apart = "\n\n" if any(entry.lines for entry in part.entries) else "\n"
    return [*lines, *filter(None, [apart.join(map(_entry, part.entries))])]


def _on_a_sheet(entry: SheetEntry) -> str:
    said = ", ".join(filter(None, [entry.title, entry.place, entry.url]))
    top = f"{said} ({entry.when})" if entry.when else said
    texts = [
        "\n".join(f"- {line}" if each.points else line for line in each.lines)
        for each in entry.said
    ]
    kind, names = entry.names
    if names:
        texts.append(f"{kind}: {', '.join(names)}")
    texts.append(", ".join(text for text, _ in entry.ways))
    return "\n".join(filter(None, [top, "\n\n".join(filter(None, texts))]))


def _entry(entry: CvEntry) -> str:
    said = ", ".join(filter(None, [entry.title, entry.place, entry.url]))
    top = f"{said} ({entry.when})" if entry.when else said
    return "\n".join([top, *(f"- {line.text}" for line in entry.lines)])
