"""Where the copies are kept: a private store at Vercel Blob, away from the database at Supabase.

On Vercel each request brings a short-lived token for it along, so there's no key to lose. Anywhere
else it takes the store's own token. https://vercel.com/docs/vercel-blob/private-storage
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Any
from urllib.parse import quote

import httpx

from landswell.core.config import Settings

API = "https://vercel.com/api/blob"
# The header with the short-lived one.
VERCEL_SAYS = "x-vercel-oidc-token"
_TIMEOUT = httpx.Timeout(60.0, connect=10.0)
# An hour. Nobody reads a copy twice, and a deleted one shouldn't stay in a cache for a month.
_CACHED_SECONDS = "3600"
# A store's own token: this, the name of the store, and the secret part.
_BEGINS = "vercel_blob_rw_"


class StoreError(Exception):
    """It refused or didn't answer. The message goes to our log."""


@dataclass(frozen=True)
class Kept:
    path: str
    size: int
    at: datetime


class CopyStore:
    def __init__(self, settings: Settings, request_token: str | None = None) -> None:
        """Raises StoreError when there's no store, or no way in."""
        own = settings.blob_read_write_token
        store = settings.blob_store_id
        self._headers = {"x-api-version": "12"}
        if store and request_token:
            token = request_token
            self._headers["x-vercel-blob-store-id"] = store
        elif own and own.get_secret_value().startswith(_BEGINS):
            token = own.get_secret_value()
            # The store's name is part of its token.
            store = token.removeprefix(_BEGINS).partition("_")[0]
        else:
            raise StoreError("There's no store for the copies, or no token for it.")
        self._headers["Authorization"] = f"Bearer {token}"
        self._files = f"https://{store.lower()}.private.blob.vercel-storage.com"

    async def put(self, path: str, data: bytes) -> None:
        await self._call(
            "PUT",
            API,
            params={"pathname": path},
            content=data,
            headers={
                "x-vercel-blob-access": "private",
                "x-add-random-suffix": "0",
                "x-allow-overwrite": "1",
                "x-content-type": "application/octet-stream",
                "x-cache-control-max-age": _CACHED_SECONDS,
            },
        )

    async def read(self, path: str) -> bytes:
        return (await self._call("GET", f"{self._files}/{quote(path)}")).content

    async def all(self, folder: str) -> list[Kept]:
        """What's in a folder, the oldest first."""
        found: list[Kept] = []
        params = {"prefix": folder, "limit": "1000"}
        while True:
            page: dict[str, Any] = (await self._call("GET", API, params=params)).json()
            found += [
                Kept(each["pathname"], each["size"], datetime.fromisoformat(each["uploadedAt"]))
                for each in page["blobs"]
            ]
            if not page.get("hasMore"):
                return sorted(found, key=lambda each: each.at)
            params["cursor"] = page["cursor"]

    async def delete(self, *paths: str) -> None:
        """One that's already gone is fine."""
        if paths:
            await self._call("POST", f"{API}/delete", json={"urls": list(paths)})

    async def _call(
        self, method: str, url: str, headers: dict[str, str] | None = None, **options: Any
    ) -> httpx.Response:
        try:
            async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
                response = await client.request(
                    method, url, headers={**self._headers, **(headers or {})}, **options
                )
        except httpx.HTTPError as exc:
            raise StoreError(f"{method} didn't work: {type(exc).__name__}") from exc
        if response.status_code != 200:
            raise StoreError(f"{method} got {response.status_code}: {response.text[:200]}")
        return response
