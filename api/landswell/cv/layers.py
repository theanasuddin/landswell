"""A profile with changes in it, so that other changes can go on top.

A version of a CV is a list of changes to the profile, and the CV for a job is a list of changes
to a version. Whatever looks at the second list gets the profile the way the first one leaves it,
and needs to know nothing about versions.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import replace
from typing import Any

from sqlalchemy import inspect

from landswell.cv.changes import Change, Place, key_of, key_of_own, place_of
from landswell.cv.document import ByPlace, is_on_cv, place_in, skills_after
from landswell.db.models import Base, Profile, ProfileItem, ProfileSkill
from landswell.profile.store import ProfileParts


def with_changes(
    profile: Profile, parts: ProfileParts, changes: Iterable[Change]
) -> tuple[Profile, ProfileParts]:
    """Copies that say what the CV says once the accepted changes are in it. The database never
    hears of them."""
    accepted = [change for change in changes if change.state == "accepted"]
    if not accepted:
        return profile, parts
    made = ByPlace(at_home(accepted, profile, parts), marked=False)
    items = [_item(item, made) for item in parts.items]
    if order := made.of("projects"):
        # Only the order within a kind counts.
        items.sort(key=lambda it: place_in(order.after, it.title) if it.kind == "project" else 0)
    return (
        _copy(
            profile,
            headline=made.text("headline", profile.headline).text,
            summary=made.text("summary", profile.summary).text,
            own_sections=[_own(own, made) for own in profile.own_sections or ()],
        ),
        replace(parts, items=items, skills=_skills(profile, parts.skills, made.of("skills"))),
    )


def _item(item: ProfileItem, made: ByPlace) -> ProfileItem:
    key = key_of(item)
    lines = list(item.highlights)
    if order := made.of("points", key):
        lines.sort(key=lambda line: place_in(order.after, line))
    return _copy(
        item,
        highlights=[said for line in lines if (said := made.text("line", line).text)],
        on_cv=made.takes(key, on_cv=is_on_cv(item)),
    )


def _own(own: Mapping[str, Any], made: ByPlace) -> dict[str, Any]:
    takes = made.takes(key_of_own(own["heading"]), on_cv=own.get("on_cv", True))
    return {**own, "on_cv": takes}


def _skills(
    profile: Profile, skills: Sequence[ProfileSkill], change: Change | None
) -> Sequence[ProfileSkill]:
    known = {skill.name: skill for skill in skills}
    return [
        known.get(name) or ProfileSkill(user_id=profile.user_id, name=name)
        for name in skills_after([skill.name for skill in skills], change)
    ]


def _copy[Row: Base](row: Row, **instead: Any) -> Row:
    """The same row with something else in some columns, and no part of any session."""
    table = type(row)
    values = {column.key: getattr(row, column.key) for column in inspect(table).column_attrs}
    return table(**values | instead)


def at_home(changes: Iterable[Change], profile: Profile, parts: ProfileParts) -> list[Change]:
    """A version lasts for months, and someone corrects the dates of a job in the meantime. Then
    it has another key. What was said about it is still about the same job, as long as its title
    or its lines tell it from the others."""
    names = [(key_of(item), item.title) for item in parts.items]
    names += [(key_of_own(own["heading"]), own["heading"]) for own in profile.own_sections or ()]
    lines = [(key_of(item), item.highlights) for item in parts.items]
    there = {key for key, _ in names}

    def moved(change: Change) -> Change:
        if change.entry is None or change.entry in there:
            return change
        if change.kind in ("left_out", "put_on"):
            same = [key for key, name in names if name == change.was]
        else:
            same = [key for key, texts in lines if set(texts) & set(change.before)]
        return replace(change, entry=same[0]) if len(same) == 1 else change

    return [moved(change) for change in changes]


def lines_said(changes: Iterable[Change]) -> dict[str, str]:
    """What a version makes of the lines of the profile."""
    return {
        change.was: change.text
        for change in changes
        if change.kind == "line" and change.state == "accepted"
    }


def carried(
    changes: Iterable[Change], old: Mapping[str, str], new: Mapping[str, str]
) -> list[Change]:
    """The changes for a job, when what they begin from says its lines in other words than it
    did. `old` and `new` have those, by what the profile says. What's about a line that isn't
    there any more keeps the words it had, in case it comes back."""
    on_profile = {text: line for line, text in old.items() if text}

    def now(line: str) -> str:
        line = on_profile.get(line, line)
        return new.get(line) or line

    def moved(change: Change) -> Change:
        if change.kind == "line":
            return replace(change, before=(now(change.was),))
        if change.kind == "points":
            before, after = map(now, change.before), map(now, change.after)
            return replace(change, before=tuple(before), after=tuple(after))
        return change

    return [moved(change) for change in changes]


def seen_from(change: Change, profile: Profile, parts: ProfileParts) -> Change:
    """The change as it is on top of this profile, to look at. What it was made for may have said
    something else."""
    if change.kind in ("headline", "summary"):
        now = (getattr(profile, change.kind) or "").strip()
        return replace(change, before=(now,) if now else ())
    if change.kind == "skills":
        names = [skill.name for skill in parts.skills]
        asked = replace(change, state="open")
        return replace(change, before=tuple(names), after=skills_after(names, asked))
    if change.kind == "points":
        same = [item.highlights for item in parts.items if key_of(item) == change.entry]
        return _sorted(change, same[0]) if same else change
    if change.kind == "projects":
        on_it = [item for item in parts.items if item.kind == "project" and is_on_cv(item)]
        return _sorted(change, [item.title for item in on_it])
    return change


def _sorted(change: Change, texts: Sequence[str]) -> Change:
    after = sorted(texts, key=lambda text: place_in(change.after, text))
    return replace(change, before=tuple(texts), after=tuple(after))


def together(first: Iterable[Change], then: Iterable[Change]) -> list[Change]:
    """One list for two, one on top of the other. What nobody accepted isn't in it."""
    found: dict[Place, Change] = {
        place_of(change): change for change in first if change.state == "accepted"
    }
    # What a line says on the profile, by what the first list makes of it.
    said = {
        change.text: change.was
        for change in found.values()
        if change.kind == "line" and change.text
    }
    for change in then:
        if change.state != "accepted":
            continue
        opposite = {"left_out": "put_on", "put_on": "left_out"}.get(change.kind)
        if opposite and found.pop((opposite, change.entry), None):  # type: ignore[arg-type]
            continue
        new = _from_the_start(change, found.get(place_of(change)), said)
        if new.after == new.before:
            found.pop(place_of(new), None)
        else:
            found[place_of(new)] = new
    return list(found.values())


def _from_the_start(change: Change, earlier: Change | None, said: Mapping[str, str]) -> Change:
    """The change the way it is from the profile's point of view."""
    if change.kind == "line":
        return replace(change, before=(said.get(change.was, change.was),))
    if change.kind == "points":
        change = replace(
            change,
            before=tuple(said.get(line, line) for line in change.before),
            after=tuple(said.get(line, line) for line in change.after),
        )
    if earlier is None:
        return change
    if change.kind == "skills":
        later = [name for name in change.before if name not in earlier.after]
        return replace(change, before=tuple(dict.fromkeys([*earlier.before, *later])))
    return replace(change, before=earlier.before)
