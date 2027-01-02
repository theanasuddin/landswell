"""Someone with a row in every table, for tests that are about all of them."""

import uuid
from datetime import UTC, date, datetime

from fastapi import FastAPI
from sqlalchemy import select

from landswell.db.models import (
    AgentRun,
    AgentStep,
    DailyUsage,
    Document,
    Email,
    Employer,
    Job,
    JobFeedback,
    JobPosting,
    JobRating,
    MarketMonth,
    ModelAccount,
    ModelConnection,
    PutOff,
    ScoutedJob,
    SecondStep,
    StruckNote,
)
from tests.jobs_helpers import add_company

A_DAY = date(2027, 1, 4)

BOATS = {
    "company_name": "Example Oy", "title": "Sailor", "url": "https://example.com/boats",
    "canonical_url": "https://example.com/boats", "description_text": "Sail the boats.",
}  # fmt: skip


async def fill_the_rest(app: FastAPI, mira: uuid.UUID) -> None:
    """A row for every table that the demo leaves empty."""
    now, run_id = datetime.now(UTC), uuid.uuid4()
    async with app.state.sessionmaker() as session:
        company = await add_company(session)
        session.add(job := Job(company_id=company.id, **BOATS, fingerprint="boats"))
        employer = await session.scalar(select(Employer.key).limit(1))
        await session.flush()
        session.add(AgentRun(id=run_id, chat_id=run_id, user_id=mira, goal="Find me a boat"))
        await session.flush()
        session.add_all(
            [
                JobPosting(
                    job_id=job.id, company_id=company.id, source="greenhouse", external_id="1",
                    url=BOATS["url"], content_hash="1", raw={"wind": None},
                ),
                AgentStep(
                    run_id=run_id, position=1, kind="search_jobs", title="Looked for boats",
                    status="done", jobs=[job.id],
                ),
                JobFeedback(user_id=mira, job_id=job.id, verdict="good", reasons=[]),
                JobRating(user_id=mira, job_id=job.id, position=1),
                ScoutedJob(user_id=mira, job_id=job.id),
                StruckNote(user_id=mira, employer_key=employer, said="They like, \"boats\"\n."),
                PutOff(user_id=mira, key="boats", until=now),
                MarketMonth(month=A_DAY, counts={"boats": 1}, counted_at=now),
                DailyUsage(user_id=mira, action="read_cv", day=A_DAY, used=1),
                SecondStep(user_id=mira, spare_hash=b"\x00\\"),
                ModelAccount(user_id=mira, sealed_key=b"\x00\xff", key_name=""),
                ModelConnection(
                    user_id=mira, provider="custom", name="Mira's \\ server", speaks="chat",
                    address="https://models.example/v1", sealed_key=b"\x00\\",
                ),
                Email(user_id=mira, kind="week", key="boats", subject="", plain=" ", html="<p>"),
                Document(
                    user_id=mira, file_name="Mira's \\ CV, new.pdf", mime_type="application/pdf",
                    size_bytes=1, sha256="1", storage_path="a", plain_text="\\N\n\n\\.\n",
                ),
            ]
        )  # fmt: skip
        await session.commit()
