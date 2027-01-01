"""Several versions of someone's CV, each for a kind of work."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Response
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.api.cvs import change_out
from landswell.api.files import A_FILE, FileFormat, file_of, set_in_type
from landswell.api.problems import LIMIT, NONE, NOT_NOW, in_plain_words
from landswell.api.schemas import (
    ERROR_RESPONSES,
    CvDecisionIn,
    CvDocumentOut,
    CvEntryIn,
    CvLengthOut,
    CvSkillsIn,
    CvVersionIn,
    CvVersionNewIn,
    CvVersionOut,
    CvVersionPageOut,
    CvVersionsOut,
    CvWordingIn,
    KindOfWorkOut,
)
from landswell.applications import board
from landswell.core.auth import CurrentUserDep
from landswell.core.db import SessionDep
from landswell.cv import versions
from landswell.cv.starts import how_often, versions_of
from landswell.db import repositories
from landswell.db.models import CvVersion
from landswell.matching.person import wanted_work
from landswell.profile.store import read_parts
from landswell.reading.roles import ROLES, closeness
from landswell.typeset.store import read_choices, version_for

router = APIRouter(prefix="/cv-versions", tags=["cvs"], responses=ERROR_RESPONSES)


def _out(version: CvVersion, used_by: int) -> CvVersionOut:
    return CvVersionOut(
        id=version.id,
        name=version.name,
        roles=version.roles,
        changed=len(version.changes),
        used_by=used_by,
        updated_at=version.updated_at,
    )


async def _page(session: AsyncSession, version: CvVersion) -> CvVersionPageOut:
    found = await versions.look(session, version)
    used_by = (await how_often(session, version.user_id)).get(version.id, 0)
    return CvVersionPageOut(
        **_out(version, used_by).model_dump(),
        cv=CvDocumentOut.model_validate(found.marked),
        changes=[change_out(change) for change in found.changes],
        skills_left_out=found.skills_left_out,
    )


async def _mine(version_id: uuid.UUID, user: CurrentUserDep, session: SessionDep) -> CvVersion:
    with in_plain_words():
        return await versions.find(session, user.id, version_id)


async def _mine_to_change(
    version_id: uuid.UUID, user: CurrentUserDep, session: SessionDep
) -> CvVersion:
    with in_plain_words():
        return await versions.find(session, user.id, version_id, to_change=True)


type Mine = Annotated[CvVersion, Depends(_mine)]
type MineToChange = Annotated[CvVersion, Depends(_mine_to_change)]


@router.get("")
async def read_versions(user: CurrentUserDep, session: SessionDep) -> CvVersionsOut:
    """Their versions, and the kinds of work that one can be for."""
    profile = await repositories.get_or_create_profile(session, user.id, user.email)
    wants = await repositories.get_preferences(session, user.id)
    wanted = wanted_work(profile, await read_parts(session, user.id), wants)
    used = await how_often(session, user.id)
    return CvVersionsOut(
        items=[_out(each, used.get(each.id, 0)) for each in await versions_of(session, user.id)],
        at_most=versions.MOST_VERSIONS,
        work=[
            KindOfWorkOut(value=role, label=ROLES[role])
            for role in sorted(ROLES, key=lambda role: -(closeness(wanted, [role]) or 0))
        ],
    )


@router.post("", status_code=201, responses={**NONE, **NOT_NOW})
async def add_version(
    body: CvVersionNewIn, user: CurrentUserDep, session: SessionDep
) -> CvVersionPageOut:
    """A new version: like the CV they've got ready for a job, or their profile with what these
    jobs ask for on top."""
    await repositories.get_or_create_profile(session, user.id, user.email)
    with in_plain_words():
        like = await board.find(session, user.id, body.application) if body.application else None
        version = await versions.create(session, user.id, body.name, body.roles, like=like)
    await session.commit()
    return await _page(session, version)


@router.get("/{version_id}", responses=NONE)
async def read_version(version: Mine, session: SessionDep) -> CvVersionPageOut:
    return await _page(session, version)


@router.put("/{version_id}", responses={**NONE, **NOT_NOW})
async def rename_version(
    body: CvVersionIn, version: MineToChange, session: SessionDep
) -> CvVersionPageOut:
    """What it's called, and which jobs it's for."""
    with in_plain_words():
        await versions.rename(session, version, body.name, body.roles)
    await session.commit()
    return await _page(session, version)


@router.delete("/{version_id}", status_code=204, responses=NONE)
async def delete_version(version: MineToChange, session: SessionDep) -> None:
    """A CV that went out with it, or that someone has worked on, still says the same. The others
    begin from the profile again."""
    await versions.delete(session, version)
    await session.commit()


@router.put("/{version_id}/like/{application_id}", responses={**NONE, **NOT_NOW})
async def make_like(
    application_id: uuid.UUID, user: CurrentUserDep, version: MineToChange, session: SessionDep
) -> CvVersionPageOut:
    """Make it say what the CV for a job says."""
    with in_plain_words():
        application = await board.find(session, user.id, application_id)
    await versions.take_over(session, version, application)
    await session.commit()
    return await _page(session, version)


@router.post("/{version_id}/sort", responses={**NONE, **NOT_NOW})
async def sort_version(version: MineToChange, session: SessionDep) -> CvVersionPageOut:
    """Put first what the open jobs of these kinds ask for. What's in an order of its own stays."""
    with in_plain_words():
        await versions.put_first(session, version)
    await session.commit()
    return await _page(session, version)


@router.put("/{version_id}/wording", responses={**NONE, **NOT_NOW})
async def reword_version(
    body: CvWordingIn, version: MineToChange, session: SessionDep
) -> CvVersionPageOut:
    """A headline, a summary or a line in their own words, or a line less."""
    with in_plain_words():
        await versions.write_by_hand(session, version, body.kind, body.line, body.text)
    await session.commit()
    return await _page(session, version)


@router.put("/{version_id}/skills", responses={**NONE, **NOT_NOW})
async def list_skills_of_version(
    body: CvSkillsIn, version: MineToChange, session: SessionDep
) -> CvVersionPageOut:
    """Which skills it names, in their order."""
    await versions.list_skills(session, version, body.names)
    await session.commit()
    return await _page(session, version)


@router.put("/{version_id}/entries/{key}", responses={**NONE, **NOT_NOW})
async def leave_out_of_version(
    key: str, body: CvEntryIn, version: MineToChange, session: SessionDep
) -> CvVersionPageOut:
    """Do without a job, a project or a degree, or put it back."""
    with in_plain_words():
        await versions.leave_out(session, version, key, out=body.left_out)
    await session.commit()
    return await _page(session, version)


@router.put("/{version_id}/changes/{change_id}", responses={**NONE, **NOT_NOW})
async def undo_in_version(
    change_id: str, body: CvDecisionIn, version: MineToChange, session: SessionDep
) -> CvVersionPageOut:
    """Take a change back. All there is to say about one in a version is that it goes."""
    if body.state != "accepted":
        with in_plain_words():
            await versions.take_back(session, version, change_id)
        await session.commit()
    return await _page(session, version)


@router.get("/{version_id}/length", responses={**NONE, **LIMIT})
async def measure_version(version: Mine, session: SessionDep) -> CvLengthOut:
    """How many pages the PDF takes."""
    paper = await version_for(session, version)
    design = (await read_choices(session, version.user_id)).design(paper.written)
    fitted = await set_in_type(session, version.user_id, paper, design)
    return CvLengthOut(pages=fitted.printed.pages, at_most=design.pages)


@router.get(
    "/{version_id}/{format}",
    response_class=Response,
    responses={**NONE, **LIMIT, **A_FILE},
)
async def version_as_file(format: FileFormat, version: Mine, session: SessionDep) -> Response:
    return await file_of(session, version.user_id, await version_for(session, version), format)
