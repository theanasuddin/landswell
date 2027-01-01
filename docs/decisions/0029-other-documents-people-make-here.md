# 29. Other documents are made here, and no model reads them

Date: 2027-01-01. Status: accepted.

## Context

Some employers want more than a CV and a letter. Universities ask for a research plan or a teaching portfolio,
agencies for samples of somebody's work, and nearly everyone asks for references in the end. In some 1,400 ads
on the boards that Landswell reads, 27 asked for a letter and 17 for samples of work. None wanted a research
plan, because those jobs are on other sites, and people add them by link.

So far Landswell could only say that something was missing. People wrote it in Word, in another typeface, and
sent it as `references_final2.pdf`.

## Decision

There are three kinds of documents to make, and each is built from what it needs:

- A list of references has people on it: who they are, how they know the person, how to reach them, and whether
  they've said yes. The last one isn't on paper. Until it's ticked, "What to send" says whom to ask first.
- A project sheet has projects, jobs, volunteer work and publications from the profile. It holds a key, a few
  sentences for someone who has never seen the thing, the tools, and the points to leave out. Names, dates and
  the points themselves come from the profile each time.
- A text has a title and parts with headings. That covers a research plan, a personal statement, a short bio and
  whatever else an employer thinks of. The usual ones begin with the headings that
  [Finnish universities ask for](https://www.utu.fi/sites/default/files/public%3A/media/file/Research_plan_instructions_0.pdf).

All of them have the design and the name at the top of the CV, as a PDF, in Word or in LaTeX. The title is what
the file is called: `Mira-Lind-Research-Plan-Kaarnavene-Labs.pdf`.

A document is for every employer, or for one. One that was made for a job goes along with that job and stays out
of sight for all others, so nobody sends the reasons for one university to another.

No model sees any of it, also not the agent. A list of references has names and numbers of people who never
signed up here. A research plan can hold ideas that aren't published yet.

When an ad calls the letter a motivation letter, "What to send" and the file call it that, too.

## Options we turned down

- Having a model write a research plan or a personal statement. Our checks hold a sentence to the ad and the
  profile, and most of what belongs in such a text is in neither. An answer to a question on a form is written
  with those checks, and people can turn it into a document of its own.
- One more kind of uploaded file, with the source beside it. An upload has pages, a scan, bars and a kind that we
  guess. These have none of that, and they change with the profile and the design. So they have a table of
  their own.
- A template for each kind of employer. The list would never end, and the headings can be changed anyway.
- References on the CV. People can still do that (decision 14), but the
  [usual advice](https://ida.dk/en/career-and-legal-advice/job-search/how-to-use-references-in-your-job-search)
  is to hand them over when an employer asks.
- Keeping the finished PDF. It would show the old phone number after the profile has a new one.

## What it means

- `sheets/` has them, and the table is `sheets`. In the app they're called documents, like everything else
  that goes along.
- `attachments/pack.py` and `attachments/advice.py` treat a sheet like an uploaded document. Whatever looks at
  what goes along gets both, and has to cope with one that has no pages counted yet.
- When a job is deleted, the document made for it stays and keeps the name of the employer, so it still isn't
  suggested to others.
