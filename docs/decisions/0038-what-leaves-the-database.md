# 38. Whole ads stay in the database

Date: 2027-01-02. Status: accepted.

## Context

Supabase's free plan lets 5 GB a month leave the database. In the twelve days after 21 December Landswell took out
5.77 GB, with six people on it. The database itself holds 126 MB.

A count of every answer showed where it went:

- Checking a job board fetched all its jobs with their ads, and the words Postgres keeps for searching, to compare
  them with the board. That happened every four hours for 60 boards.
- Working out somebody's scores fetched what all 2,400 open jobs ask for, for each person again.
- Every run of the scheduler opened some fifty connections, because a session gives its connection back with each
  commit and we keep no pool. By our count, runs in which nothing happened took more than half of the 240 MB of
  a quiet day.
- After a change to our reading rules, every ad was fetched twice more, once for each model that makes vectors.

## Decision

An ad is about twenty times as long as everything else we know of a job. So `Job` leaves `description_html`,
`description_text` and `search_vector` out unless a query asks for them with `THE_AD`, and SQLAlchemy raises an
error when code touches a text that wasn't fetched. A list can't bring the ads along by accident.

What ads ask for is fetched once for each reading of an ad and kept in the memory of the process
(`matching/remembered.py`). A reading never changes: new ones have a later time.

The scheduler stays on one connection (`on_one_connection` in `core/db.py`). Whoever reads an ad again also says
whether its words are still the same, and then its vectors stay.

`tests/test_traffic.py` holds all of this in place.

| | before | now |
| --- | --- | --- |
| a minute in which nothing happens | 0.1 MB | 0.01 MB |
| checking all job boards once | 22.6 MB | 1.7 MB |
| a page of jobs | 388 KB | 71 KB |
| a visit to Insights | 3.2 MB | 0.4 MB |

These are local numbers, with 1,411 open jobs.

## Options we turned down

- A paid plan. Landswell costs nothing to run, and the cause was ours.
- Reading the boards less often. New jobs would come later, and it would only hide the waste.
- A cache outside the process, such as Redis. It's one more service that can fail, and a process that the scheduler
  calls every minute usually stays warm anyway.

## What it means

- A query that needs an ad says so: `select_jobs(user, with_ads=True)`, `.options(*THE_AD)`, or `with_the_ad` for
  one job.
- A new column that scores depend on belongs in `ASKS`, and may only change together with `read_at`.
- A process that has just begun fetches what all open jobs ask for once, some 5 MB.
