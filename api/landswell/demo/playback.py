"""Writing down how a model got to a text, step by step, and showing it again to visitors.

The real thing is over in a few seconds, which is too quick to follow, so it's played back slower.
"""

import asyncio
import time
from collections.abc import Collection, Iterable, Sequence
from dataclasses import asdict
from typing import Any, TypedDict

from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from landswell.core.steps import Step, TellSteps
from landswell.db.models import DemoRun

# Whoever watches should see a model at work, and not one that waits for its turn.
WAITED = 15_000
# How long a step works at least and at most, and how long there is to read what it found.
WORKS, WORKS_AT_MOST, READS = 0.8, 2.5, 1.5


class Frame(TypedDict):
    # How many milliseconds after the one before.
    after: int
    # All the steps as they were then.
    steps: list[dict[str, Any]]


class Recorder:
    """Hears of every step, and keeps when that was."""

    def __init__(self) -> None:
        self.frames: list[Frame] = []
        self._last = time.monotonic()

    async def listen(self, steps: Sequence[Step]) -> None:
        now = time.monotonic()
        # Copies, because the steps go on changing.
        shown = [asdict(step) for step in steps]
        self.frames.append({"after": round((now - self._last) * 1000), "steps": shown})
        self._last = now


def went_wrong(steps: Iterable[Step]) -> str | None:
    """Why nobody should watch these."""
    for step in steps:
        if step.status != "done" or step.milliseconds > WAITED:
            return f"\u201c{step.title}\u201d took {step.milliseconds} ms and is {step.status}."
    return None


async def keep(sessions: async_sessionmaker[AsyncSession], goal: str, **values: Any) -> None:
    """In place of the recording before, if there's one."""
    async with sessions() as session:
        await session.execute(
            insert(DemoRun)
            .values(goal=goal, **values)
            .on_conflict_do_update(index_elements=["goal"], set_=values | {"made_at": func.now()})
        )
        await session.commit()


def last_steps(kept: DemoRun) -> list[Step]:
    return [Step(**step) for step in kept.frames[-1]["steps"]]


async def show(frames: Iterable[dict[str, Any]], tell: TellSteps) -> None:
    for frame in frames:
        steps = [Step(**step) for step in frame["steps"]]
        await asyncio.sleep(pause(steps, frame["after"]))
        await tell(steps)
    await asyncio.sleep(READS)


def pause(steps: Collection[Step], after: int) -> float:
    """How many seconds to wait before showing these."""
    *before, last = steps
    if last.status == "working":
        return READS if before else 0
    return min(max(after / 1000, WORKS), WORKS_AT_MOST)
