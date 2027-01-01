"""What people change on a CV themselves: a text, what's on it, and its skills.

Each of these takes the changes there are and gives them back with one more, one less, or one
instead of another. It works the same on the CV for a job and on a version of someone's CV.
"""

from collections.abc import Sequence
from dataclasses import replace

from landswell.cv.changes import (
    Change,
    ChangeKind,
    TextKind,
    key_of,
    key_of_own,
    new_id,
    place_of,
)
from landswell.cv.document import is_on_cv
from landswell.db.models import Profile
from landswell.profile.store import ProfileParts


class NoSuchChange(Exception):
    """It's gone, because the profile or the suggestions changed."""


def reworded(
    profile: Profile,
    parts: ProfileParts,
    changes: Sequence[Change],
    kind: TextKind,
    line: str,
    text: str,
) -> list[Change]:
    """With a headline, a summary or a line in their own words. `line` is what a line says on the
    profile. The CV does without the line when `text` is empty."""
    entry: str | None = None
    if kind == "line":
        before = line
        items = [item for item in parts.items if line in item.highlights]
        if not items:
            raise NoSuchChange
        entry = key_of(items[0])
    else:
        before = ((profile.headline if kind == "headline" else profile.summary) or "").strip()
    mine = Change(
        new_id(),
        kind,
        before=(before,) if before else (),
        after=(text,) if text else (),
        entry=entry,
        state="accepted",
        by_hand=True,
    )
    return _said(changes, mine, text != before)


def relisted(parts: ProfileParts, changes: Sequence[Change], names: Sequence[str]) -> list[Change]:
    """With these skills, in this order. They may be new ones."""
    now = tuple(skill.name for skill in parts.skills)
    mine = Change(new_id(), "skills", now, tuple(names), state="accepted", by_hand=True)
    return _said(changes, mine, mine.after != now)


def taken_off(
    profile: Profile, parts: ProfileParts, changes: Sequence[Change], entry: str, *, out: bool
) -> list[Change]:
    """Without a job, a project or a section of their own, or with it."""
    found = {key_of(item): (item.title, is_on_cv(item)) for item in parts.items}
    for own in profile.own_sections or ():
        found[key_of_own(own["heading"])] = own["heading"], own.get("on_cv", True)
    if entry not in found:
        raise NoSuchChange
    name, on_cv = found[entry]
    kind: ChangeKind = "left_out" if on_cv else "put_on"
    mine = Change(new_id(), kind, (name,), (), entry=entry, by_hand=True)
    old = _at_its_place(changes, mine)
    if out == on_cv:
        return instead(changes, old, replace(old or mine, state="accepted"))
    # It's the way it is on their other CVs again.
    return instead(changes, old, replace(old, state="skipped") if old and not old.by_hand else None)


def _said(changes: Sequence[Change], mine: Change, different: bool) -> list[Change]:
    old = _at_its_place(changes, mine)
    if old:
        # What the ad wants there is still worth seeing.
        mine = replace(mine, id=old.id, ad=old.ad)
    return instead(changes, old, mine if different else None)


def _at_its_place(changes: Sequence[Change], mine: Change) -> Change | None:
    return next((each for each in changes if place_of(each) == place_of(mine)), None)


def instead(changes: Sequence[Change], old: Change | None, new: Change | None) -> list[Change]:
    """The changes with one put in the place of another, added, or taken away."""
    kept = [new if change is old else change for change in changes]
    return [change for change in [*kept, None if old else new] if change]
