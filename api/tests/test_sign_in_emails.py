"""The emails that Supabase sends for us. What we'd paste there has to be what's in the code."""

import re

import pytest

from landswell.emails.sign_in import TEMPLATES
from landswell.scripts.email_templates import FOLDER

# Supabase fills these in, and anything else between braces would come out empty. The code is only
# in the one that somebody waits for.
LINK = {"{{ .SiteURL }}", "{{ .TokenHash }}"}


@pytest.mark.parametrize(
    ("name", "kind", "known"),
    [("invite.html", "invite", LINK), ("magic-link.html", "email", LINK | {"{{ .Token }}"})],
)
def test_the_copies_to_paste_are_up_to_date(name: str, kind: str, known: set[str]) -> None:
    html = (FOLDER / name).read_text(encoding="utf-8")
    assert html == TEMPLATES[name], "Run python -m landswell.scripts.email_templates"
    assert set(re.findall(r"\{\{.*?\}\}", html)) == known
    link = f"{{{{ .SiteURL }}}}/auth/confirm?token_hash={{{{ .TokenHash }}}}&amp;type={kind}"
    assert html.count(f'href="{link}"') == 1
