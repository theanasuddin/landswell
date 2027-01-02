"""A fair part of the free models for everybody.

How often someone may do a thing each day is in `landswell.db.usage`. Together those limits add up
to more than the models can take, because hardly anyone uses them up. On a busy day one person
could still leave nothing for the rest. So the more people are here, the smaller everyone's part.

It only matters when it gets tight. While less than half of what the models take in a day is used,
anyone can have more than their part. After that, the rest is for those who've had less. Someone who
has the models to themselves can use all of it.

This goes by the three models at Groq, because they're asked first when someone is waiting. They
count the last 24 hours, and so do we.
"""

import uuid
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import NamedTuple

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.db.models import DailyUsage, DemoVisitor, ModelCall
from landswell.db.usage import Action, LimitReached, use_one
from landswell.demo import DEMO_PERSON
from landswell.llm.catalog import Kind
from landswell.llm.own import read_chosen
from landswell.llm.use import LATELY, MODELS

# What takes one of the shared models for a while, and the kind of work it is. Without a kind
# nobody can pick another model for it.
TAKES_A_MODEL: dict[Action, Kind | None] = {
    "run_agent": "agent",
    "write_letter": "writing",
    "write_answer": "writing",
    "write_email": "writing",
    "write_sentence": "writing",
    "suggest_cv": "cv",
    "prepare_interview": "interview",
    "practise_answer": "interview",
    "explain_match": None,
    "read_up": None,
}
# Whoever asked for something in these days is likely to come back.
HERE = 3
# From here on everyone gets their part and no more.
TIGHT = 0.5
COUNTED = [each for each in MODELS if each.questions_a_day and each.tokens_a_day]


class PartUsed(LimitReached):
    """They've had their part, and the rest is for the others."""

    # For what the agent does. The pages say when there's more.
    in_short = "You've had your part of the free models for now. The rest is for the others here."

    def __init__(self, action: Action, part: "Part") -> None:
        super().__init__(action)
        self.part = part


@dataclass(frozen=True)
class Part:
    # How many share the models, this person included.
    people: int
    # How much of everything that the models take in 24 hours this person has had, from 0 to 1.
    mine: float
    everyones: float
    # When enough of what they've had is a day old. None when they can go on.
    back_at: datetime | None

    @property
    def size(self) -> float:
        return 1 / self.people


class _Asked(NamedTuple):
    model: str
    questions: int
    tokens: int


async def part_of(session: AsyncSession, user_id: uuid.UUID, now: datetime | None = None) -> Part:
    now = now or datetime.now(UTC)
    others = await session.scalar(
        select(func.count(DailyUsage.user_id.distinct())).where(
            DailyUsage.day > now.date() - timedelta(days=HERE),
            DailyUsage.action.in_(TAKES_A_MODEL),
            DailyUsage.used > 0,
            DailyUsage.user_id.not_in([user_id, DEMO_PERSON]),
            DailyUsage.user_id.not_in(select(DemoVisitor.user_id)),
        )
    )
    tokens = ModelCall.input_tokens + ModelCall.output_tokens
    counted = (
        ModelCall.created_at > now - LATELY,
        ModelCall.provider == "groq",
        ModelCall.model.in_([each.name for each in COUNTED]),
        # The others were turned away before the model saw them.
        ModelCall.status.in_(("ok", "bad_answer")),
    )
    all_asked = await session.execute(
        select(ModelCall.model, func.count(), func.sum(tokens))
        .where(*counted)
        .group_by(ModelCall.model)
    )
    everyones = _full(_Asked(*row) for row in all_asked)
    my_calls = (
        await session.execute(
            select(ModelCall.created_at, ModelCall.model, tokens)
            .where(*counted, ModelCall.user_id == user_id)
            .order_by(ModelCall.created_at)
        )
    ).all()
    asked = [_Asked(model, 1, used) for _, model, used in my_calls]
    part = Part((others or 0) + 1, _full(asked), everyones, None)
    if part.people == 1 or everyones < TIGHT or part.mine < part.size:
        return part
    # One after the other drops out of the last 24 hours.
    dropped = (at for at, *_ in my_calls)
    oldest = next(at for gone, at in enumerate(dropped, start=1) if _full(asked[gone:]) < part.size)
    return Part(part.people, part.mine, everyones, oldest + LATELY)


def _full(asked: Iterable[_Asked]) -> float:
    """How much of what the models take in a day this is. Each has a limit of questions and one of
    tokens, and is full when it reaches one of them."""
    questions: defaultdict[str, int] = defaultdict(int)
    tokens: defaultdict[str, int] = defaultdict(int)
    for model, times, used in asked:
        questions[model] += times
        tokens[model] += used
    full = (
        max(
            questions[each.name] / (each.questions_a_day or 1),
            tokens[each.name] / (each.tokens_a_day or 1),
        )
        for each in COUNTED
    )
    return sum(min(one, 1) for one in full) / len(COUNTED)


async def take_one(session: AsyncSession, user_id: uuid.UUID, action: Action) -> None:
    """Count one use for today. Raises LimitReached, or PartUsed when others need the models more.
    Whoever brings a model of their own for it takes nothing from anyone."""
    if action in TAKES_A_MODEL:
        part = await part_of(session, user_id)
        if part.back_at and not await _brings_one(session, user_id, TAKES_A_MODEL[action]):
            raise PartUsed(action, part)
    if not await use_one(session, user_id, action):
        raise LimitReached(action)


async def _brings_one(session: AsyncSession, user_id: uuid.UUID, kind: Kind | None) -> bool:
    chosen = (await read_chosen(session, user_id)).get(kind) if kind else None
    return chosen is not None and chosen.own and not chosen.gone
