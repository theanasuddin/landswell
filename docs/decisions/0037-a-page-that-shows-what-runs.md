# 37. A public page shows whether everything runs

Date: 2027-01-02. Status: accepted.

## Context

Landswell has seven parts that can fail on their own, such as the job boards, the models and the emails.
When one is out, people can't tell whether it's them, and we only heard about it from a workflow twice a day.

## Decision

`/status` shows each part with its last 30 days. Every ten minutes the scheduler looks at all of them
(`api/landswell/status`) and adds what it saw to one row for each part and day. What's shown now comes from the same
code, so the page and the history can't disagree.

It asks as little as possible. Most answers are in our own tables already: how the last calls to the models went, when
each board was last read, whether the last email went out. Only the sign-in service gets a request.

The page needs no account, and it names no person, employer or error message. When the API doesn't answer at all, the
page says that instead, because it's part of the web app and runs without it.

The workflow that watches from outside now reads the same numbers.

## Options we turned down

- A service for status pages. The free ones ask whether an address answers, and ours also answers while no board
  can be read.
- Asking every provider every few minutes. It would use up questions that people need.

## What it means

- When the scheduler stands still, nobody looks. The gap counts against the scheduler itself.
- Days before 2 January 2027 are empty.
