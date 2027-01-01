"""A form on a web page, such as the ones that Teamtailor's career sites have.

The name of a field is what a screen reader would say: its label, the legend around a group of
buttons, or else the words right in front of it.
"""

import re
from collections.abc import Iterator
from itertools import islice

from lxml.etree import _Element

from landswell.ads.tidy import is_endless, parse_html
from landswell.forms.limits import limit_in
from landswell.forms.shapes import (
    MOST_ASKED,
    MOST_FIELDS,
    MOST_OPTIONS,
    Field,
    Form,
    Kind,
)
from landswell.forms.sorting import CONSENT, plain_label
from landswell.forms.uploads import Uploads
from landswell.letters.wishes import wants_own_words

_NOT_FIELDS = {"hidden", "submit", "button", "reset", "image", "search", "password"}
_TO_PICK = {"radio", "checkbox"}
_STAR = re.compile(
    r"[*\u2731\u2217\ufe61\u273b]|\b(?:required|mandatory|pakollinen|obligatorisk|pflichtfeld)\b"
)
_AFTER_A_STAR = re.compile(
    r"\s*[*\u2731\u2217\ufe61\u273b]\s*(?:required|mandatory|pakollinen|obligatorisk|pflichtfeld)?"
    r"\s+(?=\S)",
    re.I,
)
_LONGEST_HINT = 500
# Further up from a field, the words belong to somebody else.
_STEPS_UP = 4
_SILENT = {"script", "style", "template", "noscript", "svg", "select", "textarea", "button"}


def form_on(content: bytes, charset: str | None = None) -> Form | None:
    """The application form on a page, if there's one that we can read."""
    page = parse_html(content if charset in (None, "utf-8") else content.decode(charset, "replace"))
    if page is None or is_endless(page):
        return None
    read = [_Reader(page, form).read() for form in islice(page.iter("form"), 20)]
    asking = [form for form in read if form and (form.cv or form.files or len(form.fields) > 2)]
    return max(asking, key=lambda form: len(form.fields), default=None)


class _Reader:
    def __init__(self, page: _Element, form: _Element) -> None:
        self._form = form
        self._labels: dict[str, _Element] = {}
        for label in page.iter("label"):
            if about := label.get("for"):
                self._labels.setdefault(about, label)
        self._ids = {element.get("id"): element for element in form.iter() if element.get("id")}

    def read(self) -> Form | None:
        controls = [each for each in self._form.iter("input", "textarea", "select") if _asks(each)]
        if any(each.get("type") == "password" for each in self._form.iter("input")):
            # Somewhere to sign in
            return None
        fields: list[Field] = []
        uploads = Uploads()
        seen: set[str] = set()
        for control in controls:
            kind = _type(control)
            if kind in _TO_PICK:
                group = control.get("name") or ""
                if group in seen:
                    continue
                seen.add(group)
                together = [each for each in controls if (each.get("name") or "") == group]
                field = self._group(together)
            elif kind == "file":
                label = self._label(control)
                if label:
                    uploads.add(plain_label(label), required=self._is_required(control, label))
                continue
            else:
                field = self._field(control)
                # A box to paste the letter into, or a link to a file that's sent on its own
                if field and field.kind != "choice" and uploads.takes(field.asked):
                    uploads.add(field.asked, required=field.required)
                    continue
            if field:
                fields.append(field)
        for label in self._form.iter("label"):
            # A place to drop a file on is made by a script, and only its label is on the page.
            text = _text(label)
            if uploads.takes(plain_label(text)):
                uploads.add(text, required=_STAR.search(text.lower()) is not None)
        lines = (_text(each) for each in self._form.iter("p", "label", "legend", "div"))
        short = (line for line in lines if len(line) < 400)
        return Form(
            fields=tuple(fields[:MOST_FIELDS]),
            cv=uploads.cv,
            letter=uploads.letter,
            files=tuple(uploads.others),
            by_hand=next(filter(wants_own_words, short), None),
        )

    def _field(self, control: _Element) -> Field | None:
        label = self._label(control)
        asked, hint = _apart(label)
        if not asked:
            return None
        kind: Kind = "line"
        options: list[str] = []
        if control.tag == "textarea":
            kind = "long"
        elif control.tag == "select":
            kind = "choice"
            options = [
                text
                for option in control.iter("option")
                if option.get("value") and (text := _text(option))
            ]
        most = control.get("maxlength") or ""
        limit = int(most) if most.isdigit() and 0 < int(most) <= 10_000 else None
        return Field(
            asked=asked[:MOST_ASKED],
            hint=hint,
            kind=kind,
            required=self._is_required(control, label),
            max_chars=(limit or limit_in(label)) if kind != "choice" else None,
            options=tuple(options[:MOST_OPTIONS]),
        )

    def _group(self, together: list[_Element]) -> Field | None:
        """Buttons with one question over them."""
        first = together[0]
        options = [text for each in together if (text := self._own_label(each))]
        label = self._over(together)
        # A single box to tick asks nothing but its own words.
        if not label and len(together) == 1:
            label = options[0] if options else ""
        asked, hint = _apart(label)
        if not asked or (len(together) == 1 and CONSENT.search(asked)):
            return None
        return Field(
            asked=asked[:MOST_ASKED],
            hint=hint,
            kind="choice",
            required=self._is_required(first, label),
            options=tuple(options[:MOST_OPTIONS]),
        )

    def _label(self, control: _Element) -> str:
        return (
            self._own_label(control)
            or self._over([control])
            or _squeezed(control.get("placeholder") or control.get("title") or "")
        )

    def _own_label(self, control: _Element) -> str:
        if text := self._named_by(control, "aria-labelledby"):
            return text
        if (label := self._labels.get(control.get("id") or "")) is not None:
            return _text(label)
        if (around := next(control.iterancestors("label"), None)) is not None:
            return _text(around)
        return _squeezed(control.get("aria-label") or "")

    def _named_by(self, element: _Element, attribute: str) -> str:
        named = (self._ids.get(each) for each in (element.get(attribute) or "").split())
        return " ".join(filter(None, (_text(each) for each in named if each is not None)))

    def _over(self, together: list[_Element]) -> str:
        """The question over some buttons, or the words in front of a field without a label."""
        inside = set(together)
        for box in islice(together[0].iterancestors(), _STEPS_UP + len(together)):
            if box.tag == "fieldset" and (legend := box.find("legend")) is not None:
                return _text(legend)
            if text := self._named_by(box, "aria-labelledby"):
                return text
            others = [each for each in box.iter("input", "textarea", "select") if _asks(each)]
            if not inside.issuperset(others):
                return ""
            if inside.issubset(others) and (text := _before(box, together[0])):
                return text
            if box is self._form:
                return ""
        return ""

    def _is_required(self, control: _Element, label: str) -> bool:
        return (
            control.get("required") is not None
            or control.get("aria-required") == "true"
            or _STAR.search(label.lower()) is not None
        )


def _apart(label: str) -> tuple[str, str]:
    """The question, and the explanation that follows its star."""
    asked, *rest = _AFTER_A_STAR.split(label, maxsplit=1)
    hint = rest[0].strip() if rest else ""
    return (plain_label(asked), hint[:_LONGEST_HINT]) if asked else (plain_label(label), "")


def _asks(control: _Element) -> bool:
    return _type(control) not in _NOT_FIELDS and control.get("disabled") is None


def _type(control: _Element) -> str:
    return (control.get("type") or "text").lower() if control.tag == "input" else ""


def _before(box: _Element, control: _Element) -> str:
    """The words in a box that come before a control. The words of the control's own label don't
    count, because they're what there is to pick."""
    label = next(control.iterancestors("label"), None)
    stop = label if label is not None else control
    return _squeezed(" ".join(_words(box, stop)))


def _words(box: _Element, stop: _Element) -> Iterator[str]:
    """Its text up to `stop`."""
    todo: list[tuple[_Element | None, str | None]] = [(box, None)]
    while todo:
        element, text = todo.pop()
        if text:
            yield text
        if element is None:
            continue
        if element is stop:
            return
        if element.tag in _SILENT or not isinstance(element.tag, str):
            continue
        todo += [
            step for child in reversed(element) for step in ((None, child.tail), (child, None))
        ]
        if element.text:
            yield element.text


def _text(element: _Element) -> str:
    return _squeezed(" ".join(_words(element, element.makeelement("nothing"))))


def _squeezed(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()
