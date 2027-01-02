"""One page for each employer, however an ad writes its name."""

import hashlib
import re
import uuid
from urllib.parse import urlsplit

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.ads.employer import clean_name, key_of
from landswell.db.models import Job
from landswell.jobs.visible import visible_to

# What stands between a name and a country in some addresses: "example.co.uk".
_BEFORE_COUNTRY = {"ac", "co", "com", "gov", "net", "org"}


# What kind of company it is, at the end of a name, however it's written.
_LEGAL = re.compile(
    r"(?:-(?:oyj?|abp?|aktiebolag|publ|ky|ry|as|asa|aps|ltd|limited|inc|corp|llc|plc|gmbh|ag|se|bv|nv|sa|ou))+$"
)


def key_for(name: str) -> str:
    """`kaarnavene-labs` for "Kaarnavene Labs Oy". It stands in the address of their page."""
    if key := with_dashes(name):
        return _LEGAL.sub("", key)[:80].strip("-")
    # A name in letters that we can't write with ours.
    return f"x-{hashlib.sha256(name.strip().lower().encode()).hexdigest()[:12]}"


def with_dashes(text: str) -> str:
    """Its words in plain letters, a dash between them."""
    return re.sub(r"[^a-z0-9]+", "-", key_of(text)).strip("-")


async def names_with(session: AsyncSession, user_id: uuid.UUID, key: str) -> list[str]:
    """How the ads that someone can see write this employer's name, the most usual one first."""
    names = await session.scalars(
        select(Job.company_name)
        .where(visible_to(user_id))
        .group_by(Job.company_name)
        .order_by(func.count().desc(), Job.company_name)
    )
    return [name for name in names if key_for(name) == key]


def is_called(said: str, name: str) -> bool:
    """Whether a title is this employer's name and nothing more."""
    return bool(clean_name(said)) and key_for(said) == key_for(name)


def site_of(address: str) -> str:
    """Whose page it is: `kaarnavene.fi` for https://careers.kaarnavene.fi/jobs."""
    host = (urlsplit(address if "//" in address else f"//{address}").hostname or "").lower()
    labels = host.split(".")
    country = len(labels) > 2 and labels[-2] in _BEFORE_COUNTRY and len(labels[-1]) == 2
    return ".".join(labels[-3 if country else -2 :])


def shown_host(address: str) -> str:
    return (urlsplit(address).hostname or address).removeprefix("www.")
