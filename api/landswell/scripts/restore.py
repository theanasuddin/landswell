"""Put a weekly copy into an empty database: `uv run python -m landswell.scripts.restore`

It takes the newest copy from the store, or a file you've downloaded there. The settings are those
of the API, so DATABASE_URL says where it goes and the password for the copies comes from there too.
It asks for the password when it isn't there. docs/deploy.md has the whole way, from an empty
Supabase project on.

    --from copy.tar.gz.age   a file instead of the newest copy
    --look                   only open it and say what's in it
    --gone 5f0c... 81aa...   accounts that were deleted since, for when it can't ask the store
"""

import argparse
import asyncio
import getpass
import os
import sys
import uuid
from collections.abc import Iterable
from pathlib import Path

from pydantic import SecretStr
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.account import sign_ins
from landswell.backup.age import CannotOpen
from landswell.backup.copies import CannotRestore, Copy, put_back, rehearse, unpacked
from landswell.backup.store import CopyStore, StoreError
from landswell.backup.weekly import COPIES, gone_since, open_copy
from landswell.core.config import Settings, get_settings
from landswell.core.db import create_engine, create_sessionmaker
from landswell.db.models import Profile


async def restore(
    settings: Settings, file: Path | None, *, look: bool, gone: Iterable[uuid.UUID] = ()
) -> Copy:
    """Raises CannotRestore, CannotOpen or StoreError."""
    # `vercel env pull` brings one that works for a few hours.
    token = os.environ.get("VERCEL_OIDC_TOKEN")
    store = CopyStore(settings, token) if file is None or settings.can_back_up else None
    if file is not None:
        locked = await asyncio.to_thread(file.read_bytes)
    elif store and (kept := await store.all(COPIES)):
        locked = await store.read(kept[-1].path)
    else:
        raise CannotRestore("There's no copy in the store.")
    copy = unpacked(await asyncio.to_thread(open_copy, settings, locked))
    gone = {*gone, *(await gone_since(store) if store else [])}
    engine = create_engine(settings.database_url)
    try:
        async with create_sessionmaker(engine)() as session:
            if look:
                await rehearse(session, copy)
            else:
                await put_back(session, copy)
                for user_id in gone:
                    await _take_out(session, user_id)
                await session.commit()
    finally:
        await engine.dispose()
    return copy


async def _take_out(session: AsyncSession, user_id: uuid.UUID) -> None:
    """Someone who has deleted their account since the copy was made."""
    await session.execute(delete(Profile).where(Profile.user_id == user_id))
    await sign_ins.delete(session, user_id)


def main() -> None:
    about, _, options = (__doc__ or "").partition("\n\n")
    parser = argparse.ArgumentParser(description=about, epilog=options)
    parser.add_argument("--from", dest="file", type=Path)
    parser.add_argument("--look", action="store_true")
    parser.add_argument("--gone", type=uuid.UUID, nargs="*", default=[])
    asked = parser.parse_args()
    settings = get_settings()
    if not settings.backup_passwords:
        password = SecretStr(getpass.getpass("Password for the copies: "))
        settings = settings.model_copy(update={"backup_password": password})
    try:
        copy = asyncio.run(restore(settings, asked.file, look=asked.look, gone=asked.gone))
    except (CannotRestore, CannotOpen, StoreError) as exc:
        sys.exit(str(exc))
    done = "It opens and loads" if asked.look else "It's in"
    print(f"{done}: {copy.people} people and {copy.rows} rows from {copy.made_at:%-d %B %Y}.")
    for part in copy.parts:
        print(f"{part.rows:>8}  {part.table}")


if __name__ == "__main__":
    main()
