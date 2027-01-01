"""One application's files: the letter, the CV, and what goes along with them."""

import io
import uuid
import zipfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from landswell.attachments import service
from landswell.attachments.advice import (
    Job,
    Missing,
    called,
    missing,
    sorted_out,
    warnings,
)
from landswell.attachments.advice import Said as Advised
from landswell.attachments.asked import Asked, asked_in, letter_called
from landswell.attachments.kinds import file_names, joined, label
from landswell.attachments.together import left_off
from landswell.cv import store as cvs
from landswell.cv.wording import WORDINGS, PaperLanguage
from landswell.db.models import (
    Application,
    ApplicationText,
    Attachment,
    JobRequirements,
    Profile,
    Sheet,
)
from landswell.db.models import Job as JobRow
from landswell.forms import store as forms
from landswell.forms.shapes import Form
from landswell.letters.around import around
from landswell.letters.store import letter_of
from landswell.letters.wishes import left_to_say, wishes_in
from landswell.profile.store import read_parts
from landswell.reading.language_names import LANGUAGE_NAMES
from landswell.sheets import store as sheets
from landswell.sheets.paper import not_asked_yet
from landswell.sheets.shapes import References, content_from
from landswell.typeset.design import Choices
from landswell.typeset.paper import CvPaper, LetterPaper, file_name
from landswell.typeset.store import cv_for, letter_for, read_choices

LETTER, CV = "letter", "cv"
# About the CV, by how far it is for this job
_WHY_CV: Mapping[str | None, str] = {
    None: "Your profile, with what this job asks for on top.",
    "writing": "Suggestions for it are on their way.",
    "open": "Some suggestions for it are waiting for your yes or no.",
    "ready": "It has your changes for this job.",
}


def _why_cv(state: str | None, version: str | None, *, unasked: bool) -> str:
    if version and not state:
        return f"It's what {version} says, a version of your CV that you keep."
    if unasked and not state:
        return "Your profile, with what jobs like this ask for on top."
    return _WHY_CV[state]


@dataclass(frozen=True)
class Part:
    # "letter", "cv" or the ID of a document
    key: str
    # "Work certificate, Saunavuoro"
    label: str
    # With its ending
    name: str
    chosen: bool
    suggested: bool
    why: str
    # Without it, there's nothing to download yet.
    ready: bool = True
    paper: Attachment | Sheet | None = None


@dataclass(frozen=True)
class Pack:
    asked: Asked
    parts: tuple[Part, ...]
    missing: tuple[Missing, ...]
    notes: tuple[str, ...]
    # Whether they picked the parts themselves.
    is_theirs: bool
    # "Mira-Lind-Application-Kaarnavene-Labs", for all of it together
    name: str
    letter: LetterPaper | None
    cv: CvPaper

    @property
    def goes_out(self) -> list[Part]:
        return [part for part in self.parts if part.chosen and part.ready]


async def pack_for(session: AsyncSession, application: Application) -> Pack:
    job = await session.get_one(JobRow, application.job_id)
    needs = await session.get(JobRequirements, application.job_id)
    profile = await session.get_one(Profile, application.user_id)
    choices = await read_choices(session, application.user_id)
    asked = asked_in(job.description_html)
    unasked = job.unasked is not None
    form = await forms.kept(session, job.id)
    text = await letter_of(session, application)
    # A letter that's still a draft isn't ready to go anywhere.
    approved = text if text and text.status == "approved" else None
    letter = await letter_for(session, application, approved) if approved else None
    cv = await cv_for(session, application)
    every = (await read_parts(session, application.user_id)).items
    papers = [
        *await sheets.for_job(session, application.user_id, application.id),
        *await service.all_of(session, application.user_id),
    ]
    told = sorted_out(
        asked,
        Job(
            countries=job.countries,
            language=job.language,
            must=needs.must if needs else (),
            languages=needs.languages if needs else (),
            unasked=unasked,
        ),
        papers,
    )
    picked = application.pack
    how_far = (await cvs.standings(session, application.user_id)).get(application.id)
    written = letter.written if letter else cv.written
    says = choices.design(written).file_names
    names = file_names(
        cv.sender.name,
        [called(each.paper, for_whom=says != "short") for each in told],
        written,
    )
    parts = (
        _letter(
            asked,
            form,
            letter,
            choices,
            picked,
            is_draft=bool(text and text.body),
            unasked=unasked,
        ),
        Part(
            CV,
            label=WORDINGS["en"].cv,
            name=_named(cv, choices),
            chosen=picked.get(CV, True) if picked else True,
            suggested=True,
            why=_why_cv(how_far.state if how_far else None, cv.version, unasked=unasked),
        ),
        *(
            _paper(each, name, picked=picked["attachments"] if picked else None)
            for each, name in zip(told, names, strict=True)
        ),
    )
    chosen = [part.paper for part in parts if part.paper and part.chosen]
    files = [paper for paper in chosen if isinstance(paper, Attachment)]
    said = around(approved.around if approved else None)
    if letter and said.lists_files:
        letter = replace(letter, enclosed=_enclosed(parts, letter.written))
    both = LetterPaper(
        "", cv.sender, "", job.title, job.company_name, "", profile.updated_at.date(),
        written=written, with_cv=True,
    )  # fmt: skip
    return Pack(
        asked=asked,
        parts=parts,
        missing=tuple(
            missing(
                asked,
                papers,
                in_finland=profile.country == "Finland" or "FI" in job.countries,
                links=profile.links,
                headings=[own["heading"] for own in profile.own_sections],
            )
        ),
        notes=(
            *_languages(asked, letter, cv),
            *left_to_say(wishes_in(job.description_html), letter.text if letter else ""),
            *left_off(letter.text if letter else "", cv.cv, every, _most_skills(cv, choices)),
            *_more_files(form),
            *_ask_them_first(chosen),
            *warnings(files, one_file=bool(asked.one_file)),
        ),
        is_theirs=picked is not None,
        name=file_name(both, says),
        letter=letter,
        cv=cv,
    )


def _paper(said: Advised, name: str, picked: Sequence[str] | None) -> Part:
    paper, key = said.paper, str(said.paper.id)
    ready = isinstance(paper, Attachment) or sheets.has_something(paper)
    return Part(
        key,
        label=label(called(paper)),
        name=f"{name}.pdf",
        chosen=said.suggested if picked is None else key in picked,
        suggested=said.suggested,
        why=said.why if ready else "There's nothing in it yet.",
        ready=ready,
        paper=paper,
    )


def _ask_them_first(chosen: Sequence[Attachment | Sheet]) -> list[str]:
    """Whoever is on a list of references should know that it goes out."""
    lists = [content_from(each.content) for each in chosen if isinstance(each, Sheet)]
    names = [name for each in lists if isinstance(each, References) for name in not_asked_yet(each)]
    if not names:
        return []
    return [f"Ask {joined(names)} before you send your list of references."]


async def letter_to_send(
    session: AsyncSession, application: Application, text: ApplicationText
) -> LetterPaper:
    """As it goes out, with the list of what goes along if they want one."""
    letter = await letter_for(session, application, text)
    if not around(text.around).lists_files:
        return letter
    pack = await pack_for(session, application)
    return replace(letter, enclosed=_enclosed(pack.parts, letter.written))


def _most_skills(cv: CvPaper, choices: Choices) -> int | None:
    return choices.design(cv.written).most_skills


def _named(paper: CvPaper | LetterPaper, choices: Choices) -> str:
    return f"{file_name(paper, choices.design(paper.written).file_names)}.pdf"


def _more_files(form: Form | None) -> list[str]:
    if not form or not form.files:
        return []
    return [f"Their form has a place for other files too: {', '.join(form.files)}."]


def _letter(
    asked: Asked,
    form: Form | None,
    letter: LetterPaper | None,
    choices: Choices,
    picked: Mapping[str, Any] | None,
    *,
    is_draft: bool,
    unasked: bool,
) -> Part:
    wanted = form is not None and form.letter == "required"
    if letter is None and is_draft:
        why = "Approve it, and it comes along."
    elif letter is None:
        why = "Their form asks for one." if wanted else "There's none for this job yet."
    elif asked.no_letter:
        why = "The ad says it can do without one."
    elif wanted:
        why = "Their form asks for it."
    elif form and form.cv and not form.letter:
        why = "Their form has no place for one. In one PDF with your CV it gets there all the same."
    elif ask := asked.ask_for("letter"):
        why = "The ad says you can add it." if ask.optional else "The ad asks for it."
    elif form and form.letter:
        why = "Their form has a place for it, and a good letter helps."
    elif unasked:
        why = "It says why you write to them, so it's what counts most."
    else:
        why = "The ad doesn't mention one, and a good letter helps."
    suggested = asked.no_letter is None
    words = WORDINGS["en"]
    name = letter_called(asked, "en") or (words.unasked if unasked else words.letter)
    return Part(
        LETTER,
        label=name[0].upper() + name[1:],
        name=_named(letter, choices) if letter else "",
        chosen=picked.get(LETTER, True) if picked else suggested,
        suggested=suggested,
        why=why,
        ready=letter is not None,
    )


def _enclosed(parts: Sequence[Part], written: PaperLanguage) -> tuple[str, ...]:
    """What goes along with the letter, in its language: "CV", "Work certificate, Saunavuoro"."""
    return tuple(
        label(called(part.paper), written) if part.paper else WORDINGS[written].cv
        for part in parts
        if part.chosen and part.ready and part.key != LETTER
    )


def _languages(asked: Asked, letter: LetterPaper | None, cv: CvPaper) -> list[str]:
    """What isn't in the language that the ad wants."""
    if asked.written is None:
        return []
    papers: list[tuple[str, CvPaper | LetterPaper]] = [("CV", cv)]
    if letter:
        papers.insert(0, ("letter", letter))
    return [
        f"The ad wants everything in {LANGUAGE_NAMES[asked.written]}, and your {what} is in "
        f"{LANGUAGE_NAMES[paper.written]}."
        for what, paper in papers
        if paper.written != asked.written
    ]


async def choose(
    session: AsyncSession,
    application: Application,
    *,
    letter: bool,
    cv: bool,
    attachments: Sequence[uuid.UUID],
) -> None:
    """What they want to send, whatever we'd suggest. Documents that aren't theirs are left out.
    The caller commits."""
    own = {paper.id for paper in await service.all_of(session, application.user_id)}
    own |= {sheet.id for sheet in await sheets.all_of(session, application.user_id)}
    picked = [str(each) for each in dict.fromkeys(attachments) if each in own]
    application.pack = {LETTER: letter, CV: cv, "attachments": picked}


def as_zip(files: Sequence[tuple[str, bytes]]) -> bytes:
    """PDFs are packed already, so nothing gets smaller and it's done at once."""
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as folder:
        for name, data in files:
            folder.writestr(name, data)
    return out.getvalue()
