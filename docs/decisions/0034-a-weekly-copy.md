# 34. The app copies its own database once a week

Date: 2027-01-02. Status: accepted.

## Context

Supabase's free plan keeps no backups. A bad migration, a slip in the SQL editor or a closed project would take every
profile, letter and application with it, and nobody could bring them back.

The usual answer is a workflow on GitHub that runs `pg_dump`. It would need the password of the live database as a
secret on GitHub, and its files would lie in a public repository, locked or not.

## Decision

The API makes the copy itself, in the night to Monday, as one of the scheduler's tasks (`api/landswell/backup`).

- It reads each table with `COPY` in one transaction, so all tables are from the same moment. What can be worked out
  again stays out, such as scores and vectors, and so do demo visitors. Of the jobs it takes those that somebody did
  something with. The boards bring the others back.
- People's sign-ins come along, or they'd all have to be invited again. Phones for the second step don't.
- The copy is locked in the [age format](https://age-encryption.org) with a password, before it leaves the server.
  The `age` command opens it too, so nobody depends on our code to get at it.
- It goes to a private store at Vercel, which is another company than the one with the database. The store is free up
  to 1 GB.
- Then the same task fetches the copy, opens it and loads it into tables that vanish again. Only when every row came
  back does it count as made. A copy that nobody has restored is only a hope.
- Each copy is deleted after five weeks. So whatever somebody deletes is gone everywhere by then.
- A deleted account leaves its number beside the copies. If we ever go back to one, those accounts come out again.

When there's been no good copy for nine days, the owner gets an email, and the status page says so.

## Options we turned down

- `pg_dump` on GitHub, for the reasons above.
- A bucket in the same Supabase project. It would go down together with the database.
- Sending the copy by email. Mailboxes keep things for good, and nobody would delete them after five weeks.
- A copy each night. People change little in a week, and each copy uses up some of the free plan's traffic.

## What it means

- At worst a week's work is lost.
- Uploaded files aren't in the copy, because the API can only open a file with its owner's token. Their text is, since
  that's in the database.
- A new table has to be copied or be named in `LEFT_OUT`. A test fails until it's one of the two.
- Without the password the copies are worthless. It's made from `SEALING_SECRET` or the key to Groq, unless
  `BACKUP_PASSWORD` is set.
