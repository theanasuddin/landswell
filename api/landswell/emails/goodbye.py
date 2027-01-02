"""The last email: the account is gone. It's sent right away and kept nowhere, because there's
nobody left here that it could belong to."""

import logging
import uuid

from landswell.backup.weekly import KEPT_FOR
from landswell.core.config import Settings
from landswell.emails.page import Item, Listing, Page, as_html, as_plain
from landswell.emails.send import NotSent, as_message, send

log = logging.getLogger(__name__)


async def say_goodbye(settings: Settings, to: str | None) -> None:
    """When it doesn't go out, their account is gone all the same."""
    if not to or not settings.can_email:
        return
    page = write_goodbye(settings)
    message = as_message(
        settings, to=to, subject=page.subject, plain=as_plain(page), html=as_html(page),
        key=f"goodbye-{uuid.uuid4()}",
    )  # fmt: skip
    try:
        await send(settings, message)
    except NotSent as exc:
        log.warning("The email about a deleted account didn't go out: %s", exc)


def write_goodbye(settings: Settings) -> Page:
    copies = Item(
        "What's left for a while",
        "Encrypted copies of our database, for when it breaks. You're in them for up to "
        f"{KEPT_FOR.days // 7} weeks more. If we ever need one, we take your account out again.",
    )
    return Page(
        subject="Your Landswell account is deleted",
        preview="Your profile, documents and applications are gone.",
        heading="Your account is deleted",
        date="",
        summary="Your profile, documents, applications, letters and chats are gone, and so is your "
        "sign-in. Thank you for giving Landswell a try.",
        blocks=(
            Listing(
                "Good to know",
                (
                    *((copies,) if settings.can_back_up else ()),
                    Item(
                        "This wasn't you?",
                        "Then somebody can read your email. Change its password first, and answer "
                        "this email. We can't bring the account back, but we can look at what "
                        "happened.",
                    ),
                ),
            ),
        ),
        small_print="This is the last email you get from us.",
    )
