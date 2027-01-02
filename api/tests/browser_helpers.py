"""The page that's open on someone's computer, and the programs there that it can reach. It does in
Python what `web/src/components/models/local-models.tsx` does."""

import asyncio
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Any, Self

import httpx

type Program = Callable[[httpx.Request], httpx.Response]


@dataclass
class OpenPage:
    client: httpx.AsyncClient
    headers: dict[str, str]
    # By origin.
    programs: dict[str, Program] = field(default_factory=dict)
    # Why it gets nowhere, in place of an answer.
    hindered: str | None = None
    # How long a program takes.
    seconds: float = 0
    # Everything it was given to carry.
    carried: list[dict[str, Any]] = field(default_factory=list)

    async def look(self, *, wait: float = 0, working: list[str] | None = None) -> Any:
        origins = list(self.programs) or ["http://localhost:11434"]
        params: dict[str, Any] = {"at": origins, "working": working or [], "wait": wait}
        answer = await self.client.get("/models/errands", params=params, headers=self.headers)
        assert answer.status_code == 200, answer.text
        return answer.json()["errands"]

    async def bring(self, errand: dict[str, Any], **said: Any) -> httpx.Response:
        return await self.client.put(
            f"/models/errands/{errand['id']}", json=said, headers=self.headers
        )

    async def carry(self, errand: dict[str, Any]) -> None:
        self.carried.append(errand)
        await asyncio.sleep(self.seconds)
        if self.hindered:
            await self.bring(errand, hindered=self.hindered)
            return
        url = httpx.URL(errand["url"])
        program = self.programs[f"{url.scheme}://{url.netloc.decode()}"]
        how = {"json": errand["body"]} if errand["body"] is not None else {}
        method = "POST" if how else "GET"
        said = program(httpx.Request(method, url, headers=errand["headers"], **how))
        sent = {"status": said.status_code, "content": said.text}
        answer = await self.bring(errand, **sent, retry_after=said.headers.get("retry-after"))
        assert answer.status_code == 204, answer.text

    @asynccontextmanager
    async def open(self) -> AsyncIterator[Self]:
        async def stay() -> None:
            while True:
                for errand in await self.look(wait=1):
                    await self.carry(errand)

        staying = asyncio.create_task(stay())
        try:
            yield self
        finally:
            staying.cancel()
            await asyncio.gather(staying, return_exceptions=True)
