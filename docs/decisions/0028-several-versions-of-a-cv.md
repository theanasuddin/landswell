# 28. A version of a CV is a list of changes to the profile

Date: 2027-01-01. Status: accepted.

## Context

Plenty of people apply for two or three kinds of work at once. A developer who knows pipelines wants one CV
for data jobs, with SQL first and the web shop further down, and another one for backend jobs. So far every
CV started from the profile, and someone with two kinds of work in mind made the same changes again for each
job.

## Decision

People can keep up to eight versions of their CV. Each has a name that only they see and the kinds of work
it's for.

A version isn't a copy of the profile. It's a list of changes to it, of the same sort as the changes for one
job (decision 7): a headline, a line in other words, the skills in another order, a project left out. So there
are three layers, and each says only what's different from the one below:

1. the profile
2. a version
3. the changes for one job

A new job or a corrected date on the profile is on every version at once, and what someone changes on a
version is on every CV that starts from it.

When someone saves a job, its CV starts from the version for that kind of work. The reader of ads already
knows the kind (decision 3). If two versions fit, the kind that the title of the job names first decides.
Nothing fits by being close: a version for analytics isn't used for data engineering unless it says so. The
page of the CV shows where it starts, and people can pick another one.

Nobody has to plan versions ahead. Whoever has a CV ready for one job can keep it as a version, and that's
where most of them should come from. A version that starts from nothing but a name begins as the profile, with
the skills on top that the open jobs of its kind ask for most.

## What happens when something changes

- An application that has gone out stays with the version it had. A new version that would fit better doesn't
  touch it.
- When a line of a version gets other words, what someone wrote for a job on top of that line stays with it.
  The same goes for picking another version: suggestions and own words move along to the line they're about.
- Updating a version from a job's CV moves the changes into the version, so the job has none of its own left.
- When a version is deleted, the CVs that were sent or worked on keep what they say. The changes of the
  version become changes for that job.
- A suggestion that changes nothing on top of a version isn't shown.

## Options we turned down

- Copies of the profile. Two copies drift apart within a month, and someone corrects a date in one of them
  only.
- Several profiles. The scores, the letters and the agent would all have to ask which one counts, and what
  someone can do doesn't depend on where they apply.
- Asking a model to write a version. It would write for a kind of job and not for an ad, and the checks hold
  sentences to an ad. The suggestions for one job do that, and a version can take them over.
- Putting the name of the version into the name of the file. Employers would read "Data jobs" on a CV and
  wonder about the others.

## What it means

- `cv/layers.py` puts one list of changes on top of another and turns two lists into one. Whatever looks at a
  job's CV gets the profile the way the version leaves it, and needs to know nothing about versions.
- `cv/starts.py` says which version a CV starts from. Every new way to get a CV out of the app has to go
  through `cvs.look` or `versions.look`, or it shows the profile.
- Letters still look at the whole profile. A version says what comes first on a CV, not what someone can do.
