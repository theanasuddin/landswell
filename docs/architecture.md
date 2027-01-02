# Architecture

Landswell has two deployable parts and one hosted backend service.

```mermaid
flowchart LR
  browser[Browser] -->|pages| web[Next.js app on Vercel]
  browser -->|JSON, bearer token| api[FastAPI on Vercel, Dublin]
  browser -->|sign-in| auth[Supabase Auth]
  web -->|refresh session cookies| auth
  api -->|SQL over the pooler| db[(Supabase Postgres)]
  api -->|check token signature| jwks[Supabase signing keys]
  api -->|CV files, with the person's token| storage[Supabase Storage]
  api -->|CVs, ads and goals, without contact details| models[Groq, then Azure and Cloudflare]
  api -->|ads and profiles, for vectors| embeddings[Cloudflare Workers AI]
  api -->|daily emails and alerts| mail[A Gmail account]
  browser & api -->|errors, without anything personal| sentry[Sentry]
```

## Web app (`web/`)

Next.js 16 with the App Router. Pages are static shells: the server sends the layout and
loading states, and the browser fetches the signed-in person's data from the API with
TanStack Query. That keeps pages fast and cheap to serve, and leaves one place, the API,
that decides who may see what.

`src/proxy.ts` runs before each app page. It refreshes the Supabase session cookies and
sends signed-out visitors to `/sign-in`. It is a convenience: the API checks the token on
every request whatever the proxy decides.

`/` is for people who don't know the app yet. It says what the app does and what it never does, shows
one match as an example, counts the open jobs (`/numbers`) and has a button for the demo and one for the
film (`/film`). Whoever is signed in goes on to `/today`.

Three more pages are for anyone who looks for work, and they're how people find the app who search for
something else. `/skills` shows what the open tech jobs in Finland ask for. The API counts it
(`insights/asked.py`, `/numbers/skills`) and leaves out a skill that fewer than three employers want, so
no single employer shows through. `/cv-designs` has the five designs with files that
`python -m landswell.scripts.cv_examples` makes with the same LaTeX as everyone's CV. `/applying-in-finland`
is a guide whose claims link to their sources. It names the day someone last read them, so read them again
before you change that day. All public pages stand in the same frame (`components/public/frame.tsx`), and
Next keeps them ready made and counts again once an hour.

Search engines get the pages that everyone can open (`PUBLIC_PAGES` in `src/lib/site.ts`): a sitemap,
one address for each page, and what it's about in the form they read (`components/seo`). `llms.txt` says
the same to assistants. The pages behind the sign-in ask not to be listed. The logo is drawn once
(`web/brand/mark.mts`), and `pnpm brand` makes everything else from it: the icons, the banner of the
README and the pictures that shared links show. `pnpm brand:screens` takes the README's pictures of the
app, from the demo.

The tour for the first visit (`components/tour`) goes from page to page with a card and puts a light on
what the card is about. `stops.ts` has the six stops, each with a path and selectors for what to point at,
and the robot takes the tour on a desktop and a phone, so a stop that has nothing to show fails there.
Today offers it until `profiles.toured_at` is set, which both answers do.

Sign-in links land on `/auth/confirm`, which handles both Supabase link styles: a
`token_hash` (from our email templates, works in any browser) and a `code` (GitHub
sign-in, same browser only). A link from an email leads on to a page with a button, and only
the button signs in. Mail programs such as Outlook open links to check them, and each of ours
works once.

Supabase sends sign-in links only to confirmed addresses. For someone who was invited, that takes
the button in the invitation, which is good for an hour. Whoever came later could ask for a link
again and again, and none would arrive. So when Supabase refuses one, the sign-in page asks our API
to confirm the address (`POST /invitations/renew`) and then asks Supabase again. The API does that
only for people who were invited. Nobody else gets in that way, because the new link goes to the
same inbox as the invitation.

The sign-in email also has six digits, for where the button opens another browser than the one that asked, such
as on an iPhone with Landswell on the home screen. They're typed into the sign-in page.

Whoever wants a second step adds an app for codes on their phone in Settings (`lib/second-step.ts`). After the
email, `/sign-in/code` asks for a code from it, or for the spare code when the phone is gone. Decision 36 has the
reasons.

API types come from `web/openapi.json`, which the API writes. CI fails if either side
drifts.

## API (`api/`)

FastAPI, deployed as one Vercel Python function in Dublin (`dub1`), next to the
database. It reads the bearer token from each request and checks its signature against
the Supabase project's public keys (JWKS, cached for 10 minutes and fetched again when an
unknown key appears). Tokens must be unexpired, issued by our project, for the
`authenticated` audience and role.

A token is good for an hour, whatever happens meanwhile. So the API also looks up whether the session behind it
still exists and whether its person has added a phone (`account/sign_ins.py`), and remembers the answer for a
minute. A session that was signed out elsewhere gets a 401. One without the code from the phone gets a 403, and it
reaches only the two routes that help someone who lost it (`api/second_step.py`).

Every query is scoped to the user id from the token. Tables live in a private `app`
schema that Supabase's public Data API doesn't expose, and row level security is on as a
second line of defence.

The function keeps no connection pool. It connects through Supabase's transaction pooler
(port 6543) with prepared statements off, which is what the pooler needs. The scheduler, which
commits often, stays on one connection for a whole run (`core/db.py`).

Supabase's free plan lets 5 GB a month out of the database, so a query takes along only what it
needs. Ads are long and come only when they're asked for (`THE_AD`), and what they ask for stays in
the memory of the process until they're read again (`matching/remembered.py`).

All errors have one shape, `{"error": {"code", "message", "fields"}}`, with messages
written for the person using the app. The web app shows them as they are.

## Database

Postgres 17 on Supabase Free, Ireland (`eu-west-1`). Alembic owns the schema. Migrations run from
GitHub Actions (`.github/workflows/migrate.yml`) through the session pooler and only add
things, so the running version keeps working while a new one deploys.

## Jobs

Jobs come from employers' public job boards on eight applicant tracking systems:
Greenhouse, Lever, Ashby, Recruitee, Teamtailor, Workable, SmartRecruiters and Personio. Each
has a feed that needs no key. `api/landswell/jobs/watchlist.py` lists the boards Landswell
follows from day one, and anyone signed in can add others.

They do that in Settings, with the employer's name or the address of its careers page, or by
adding a job from its link (`jobs/employers.py`). From a name we guess what its board may be
called, in five ways at most, and ask the systems for it. Workable shuts out programs that ask for
boards that aren't there, so it's asked last, and for one name only. From an address we take the name
in it, and don't open the page. The answer says how many jobs are open to people in Europe and
names three, so that they can tell whether it's the right employer. Once added, its board is read
like the others and everyone sees its jobs. The free database has room for some 5,000 open jobs, so
that's the limit for all employers, and one alone can bring 300. Of an employer with more than that
only the jobs in software, data and AI come in, going by their titles (`is_tech` in
`reading/roles.py`).

Four job sites with the ads of many employers come on top. Each has a row among the companies, and
`jobs.company_name` says whose job it is (`jobs/sites.py`).

- Platsbanken is the site of Sweden's public employment service. We take the ads in English in its
  field "Data/IT". Himalayas has remote jobs, and we take those in software, data and AI that people
  in Finland may apply to. Both tell what has changed and not all they have, so `companies.read_to`
  keeps how far we've read. An ad ends on a day that it names, or when the site says so. Himalayas
  only says so at the address of each ad, so 20 of them are looked at again in every reading.
- Valtiolle.fi is the site of the Finnish state, and Kuntarekry that of cities, towns and wellbeing
  services counties. Both run on one service, so one reader does for both
  (`sources/public_sector.py`). Their feed has everything that's open. Each reading goes through
  all of it, twice a day, and keeps the jobs in software, data, AI and IT, in Finnish and in English.

Why these, and which ones we left out: decisions [31](decisions/0031-more-places-to-find-jobs.md) and
[33](decisions/0033-the-public-sector-and-links-to-the-rest.md). For twelve others, such as LinkedIn and
Duunitori, the Jobs page has links that open the same search there (`web/src/lib/other-sites.ts`).

```mermaid
flowchart LR
  cron[Supabase Cron, every minute] -->|pg_net POST with secret| tick[/internal/tick/]
  tick -->|due boards| tasks[(tasks table)]
  tasks -->|lease with SKIP LOCKED| fetch[Fetch a board]
  fetch -->|feed| ats[Eight systems for job boards, four job sites]
  fetch --> ingest[Clean, place, deduplicate]
  ingest --> jobs[(jobs and job_postings)]
```

Each run of the tick queues a fetch for every board whose next read is due, then works
through queued tasks for up to 40 seconds. Supabase Cron stops waiting after 55. A
failed task is tried again after 2, 8 and 32 minutes. A board is read again every four hours,
give or take ten percent, so the reads spread out. The same queue holds CVs that wait for a
model, daily rounds and emails, and those go before the boards.

Reading a board:

1. The connector turns the feed into a common shape (`sources/`). SmartRecruiters lists its jobs
   without the ads, so those are opened one by one: new ones at once, the others once a day, and
   120 at most in one go (`jobs/boards.py`).
2. The ad's HTML is cleaned down to paragraphs, lists, headings and links. The browser
   cleans it again before showing it.
3. Locations are matched against countries, cities and words such as EMEA. Jobs only
   outside Europe are dropped, unless someone imported that job by its link. One that's on
   somebody's board stays for as long as the employer lists it, wherever it is.
4. Postings are matched to jobs: first by the board's own ID, then by a fingerprint of
   employer, title and the start of the ad, then by an ad that is at least 90 percent the
   same with the same title. So one opening listed once per city shows up once.
5. A job that stands on the employer's own board and on a job site is one job too
   (`jobs/doubles.py`). The employer's ad stays, and the other one is a link on it. It doesn't
   matter which one came first. When the site we had a job from drops it and another one still has
   it, the job moves there.
6. Postings missing from the feed are closed, and a job closes when all its postings have,
   or when the employer's own have.
   A job that comes back within two days keeps its place in the list.

When a board can't be read for two weeks, its jobs close, because nobody can say whether they're
still open. They come back with the board. A job that has been closed for 90 days is deleted with
everything we worked out about it (`jobs/cleanup.py`). It stays when it's on somebody's board or
when they judged it.

The Jobs page searches with Postgres full-text search over title, employer, department,
location and ad text, weighted in that order. Its filters stand in the address, so any list can
be bookmarked, and people can keep up to ten of them under a name (`saved_searches`). Each
saved search says how many jobs the boards have brought since the person last opened the new
ones in it. That number and the list behind it come from the same conditions, in
`jobs/listing.py`.

### Ads that people add

An ad from any other site belongs to the person who adds it, and nobody else sees it. Decision 16 has
the reasons.

```mermaid
flowchart LR
  link[A link] --> board{On a board we read?}
  board -->|yes| import[Read the board, the job is in]
  board -->|no| outside[Open the page]
  outside --> page[The ad on the page]
  browser[The page they have open] --> page
  file[PDF, Word, saved page, email] --> text[The ad in the text]
  copied[Copied text] --> text
  picture[Picture or scan] -->|a model copies the words| text
  page --> check[They check what we found]
  text --> check
  check --> job[(jobs)]
```

| File | What's in it |
| --- | --- |
| `core/outside.py`, `core/robots.py` | opens a page on any site, safely and only where programs are allowed |
| `jobs/finding.py` | what a link, a page, a text or a file leads to |
| `ads/look.py`, `ads/kind.py` | is there one ad, a list of jobs, a page that wants to see a person, or something else? |
| `ads/posting.py` | what the page tells search engines about its job |
| `ads/page.py`, `ads/tidy.py` | the ad on the page, without menus and other jobs |
| `ads/facts.py`, `ads/labels.py`, `ads/employer.py` | title, place and employer in the words around the ad |
| `ads/terms.py` | "remote three days a week" and "a permanent, full-time position" in the ad's sentences |
| `ads/plain.py`, `ads/glued.py` | the headings and points of a copied text, also when a site has stuck its lines together |
| `ads/files.py`, `documents/parts.py` | the text of a PDF, a Word file, a saved page or an email, with its headings |
| `ads/pictures.py`, `documents/scans.py` | pictures, cut into strips that a model can see whole |
| `jobs/added.py` | stores the job, takes corrections, deletes it |

`POST /jobs/look` takes a link or a text, `/jobs/look/page` a page from someone's browser and
`/jobs/look/files` files and pictures. They answer with the ad and its facts, or say why there's none
and what to do instead. `POST /jobs` stores the job. What the person says goes before what the rules
read: `jobs.stated` holds the difference, so reading the ad again changes nothing they've corrected.

In the web app, `web/src/components/jobs/add/` has the page and `web/src/lib/arrivals.ts` everything
that comes from elsewhere: the bookmark (`lib/bookmark.ts`), another page of the app, or the Share menu
of a phone. A small worker (`public/share.js`) holds on to what an Android phone shares until the page
takes it.

The tests use sites that we made up. To see how a real one comes out, run the workflow Links with its
address (`links.yml`). It opens the page the way the app does, prints what it found and stores nothing.

## What each ad asks for

Rules in `api/landswell/reading/` read every ad after it's stored. They split it into
sections by its headings, sort the lines into must-haves and nice-to-haves, find skills
from a list of some 1,200, and work out which languages, years of experience and permits the
employer wants. Which skill does instead of which is in `matching/related.py` (decision 17). Each
finding keeps the line it came from. What a job pays and whom to ask about it comes from the same rules (`salary.py`, `people.py`). The result lives in
`job_requirements`, and `READER_VERSION` marks which rules read an ad: raising it makes the
scheduler read them all again. `NORMALIZER_VERSION` in `jobs/ingest.py` does the same for how
titles, places and ad texts are cleaned, the next time each board is read.

An ad that says everything in two languages is read once. `one_language.py` keeps its English version,
or the first one where there's no English (decision 23), and `jobs.language` is the language of that
part. `applying.py` finds the sentences about applying, lists under "Please attach" and "Tell us"
included. What documents an ad asks for and what it wants to read in a letter both start from those.

CI measures how often these rules are right, on ads whose answers are written by hand. The numbers
are in `docs/evals.md`, and so are those about the checks for letters.

About one ad in fifty names the last day to apply. `reading/closing.py` finds it in English,
Finnish, Swedish, Danish and German, and fills in the year when the ad leaves it out. Many of
these ads stay up after that day. The best matches and the agent's searches then leave the job
out, while the Jobs page still lists it with the date.

An ad that isn't in English also gets an English title and summary from a model, which
translates the requirement lines one by one. A line it leaves out stays in the ad's own
language, and the original words are one click away. Raise `ENGLISH_VERSION` in
`jobs/reading.py` when the question to the model changes.

## CVs and the profile

```mermaid
flowchart LR
  file[PDF or Word file] --> text[Take out text and links]
  file --> bucket[(Private bucket)]
  text --> own[Take out interests, references and the like]
  own --> redact[Remove contact details, number the lines]
  own --> draft
  redact --> model[Model says what each line is]
  model --> draft[Copy the lines into a draft]
  text --> draft
  draft --> check[Person checks and corrects]
  check --> profile[(Profile)]
```

`documents/extract.py` takes the text out in reading order, two-column layouts included.
Scans have no text, so they're turned away with an explanation. `documents/own_sections.py`
finds interests, references, military service and driving licences by their headings, and no
model gets to see them (decision 14). `documents/redact.py` removes email addresses, phone
numbers, links, birth dates and Finnish identity codes. The model says which lines hold each
job, degree or project, and the text is copied from those lines, so the wording is always the
person's own. Models often put the wrong lines together, so `documents/points.py` finds out from
the CV itself where each point starts and ends: by its bullets, by sentences that go on, and by
lines that are full. The model's grouping counts only where that leaves a doubt. Anything the
model wrote that isn't in the CV word for word is marked on the screen where the person checks
the draft. `documents/headings.py` knows some 300 headings in four languages. They say where a part
begins, and the page of the design offers those that the person had.

Once it's checked, the draft takes the place of the profile. Only what someone keeps off their CV stays,
because the file couldn't have it (decision 15).

Files are in a private Storage bucket called `cvs`. The API has no key for it. It passes on
the person's own access token, and the bucket's policies let each person into the folder
named after their user ID.

## Matching

`matching/score.py` gives every open job a score from 0 to 100 for one person. Decision 4
lists its six parts, their weights and the limits. It's plain arithmetic over the profile, the
preferences and `job_requirements`, so it needs no model and can say what each part rests on.

```mermaid
flowchart LR
  ads[(job_requirements)] --> score[Six parts and five limits]
  profile[(Profile and preferences)] --> score
  ads --> vectors[Vectors of ads and profile]
  profile --> vectors
  vectors -->|part of the kind of work| score
  score --> matches[(matches)]
  matches --> pages[Jobs, Today and job pages]
```

The fifth limit is pay. Someone can name the lowest salary they want, in euros a month. A job whose
ad names less stays at 50 points or below, or at 70 when it's within a tenth of it. Ads that don't
name the pay score as before. Pay by the hour or the year and in other currencies is turned into euros a
month, which is a guess, so there the limit sets in later. The amount never goes to a model: the
sentences in `matching/words.py` only say that a job pays less than they want.

Scores are stored in `matches`. Each person's row in `match_profiles` holds a hash of what the
scores were made from, and each score the time it was made. When a page asks for jobs, the API
first scores again whatever has changed since: everything after an edit of the profile or the
settings, or only the ads that are new. For 1,400 ads that takes about 0.1 seconds.

The scheduler makes the vectors, 16 ads at a time, and stores them in `job_vectors` as half
precision numbers next to a hash of the text. Similarities are turned into a scale where an
ordinary ad counts as 0 and the closest one percent as 1, since raw ones all lie close
together. Until most ads have a vector, the title alone decides the kind of work.

The job page shows more than it stores. `matching/evidence.py` goes through the ad's
requirement lines and finds what answers each one: a point in the CV that names the skill, the
years added up from dated jobs, a degree or a language level. `matching/words.py` puts the
parts and limits into sentences. `matching/explain.py` asks a model to put the match in words,
only when someone presses the button, and keeps the answer until the ad or the profile
changes. `llm/grounding.py` checks what the model wrote about the person against the profile
and what it wrote about the job against the ad, and points that say more are left out.

People can call a job a good match or turn it down, which takes it off their lists. They can
also rate a sample of 40 jobs without seeing the scores. `matching/rating.py` picks the sample
and `matching/measure.py` compares the ratings with the scores and with other ways of ranking
the same jobs, among them a second embedding model that's only there for this comparison.

## The agent

`agent/` holds the CareerAssistantAgent. Decision 5 has its tools and the reasons behind them.

```mermaid
flowchart LR
  goal[A goal] --> run[A run]
  run -->|what was said so far| models[Free models in turn]
  models -->|the next call| tools[Up to thirteen tools]
  tools -->|what they found| run
  tools -->|a change| person{Yes or no}
  person --> run
  run --> check[Check each sentence]
  check --> answer[Answer with its jobs]
  run --> rows[(agent_runs and agent_steps)]
  rows -->|server-sent events| page[Agent page]
```

| File | What's in it |
| --- | --- |
| `run.py` | one run from the goal to the answer, and its limits |
| `instructions.py` | what the agent is told about its work and about the person |
| `tools.py`, `jobs.py`, `changes.py` | the tools, what they look up and what they may change |
| `links.py` | the job behind a link that the person wrote |
| `applications.py`, `stages.py` | the board as the agent sees it, and updates to it |
| `papers.py` | letters and CV changes, made by the same code as on the application's page |
| `interviews.py` | interviews that the person writes about, and the likely questions for them |
| `employers.py` | what's known about an employer, and reading up on one |
| `desk.py`, `deadline.py` | what a run knows about the person and the jobs, and how long it has |
| `models.py` | the model behind the SDK, which asks ours in turn |
| `answer.py` | the check on what the model wrote |
| `runs.py` | who may start a run, storing its steps, and going on after a yes |
| `check.py` | a trial with a made-up person |

The browser posts a goal to `/agent/runs` and gets a stream back: after every change the whole
run once more, as it stands in the database. A page that was reloaded, or another device, asks
for the same thing every two seconds until the run is over. A yes or no goes to
`/agent/runs/{id}/reply` and answers with a stream too.

What a paused run needs to go on is in `agent_runs.paused`: the state that the SDK writes and
the jobs the agent has seen. When the app itself asked whether to save the jobs in an answer, that
answer is there in place of the state. None of it leaves the server, and it's deleted when the run
is over.
Someone who deletes a chat deletes its runs and steps. Jobs they saved stay on their list, and
letters stay with their application.

While a letter is being written, the step in the run has a line for each part of it: the draft,
what the checks found, the sentences written again. `papers.py` reads them from the letter's own
row. When someone stops the run halfway, the letter is finished first and stays on its page.

## Applications

A job someone saves becomes an application in the stage "saved". From there it goes to applied,
interview and offer, and ends as closed with an outcome: they took the job, they were turned down,
nobody answered, or they withdrew. `applications` has one row for each person and job, with the
stage, the day they applied and the next step. `application_events` has the history: every move,
and the notes they write.

`applications/board.py` holds the rules, and both the API and the agent go through it, so the
history says who did what.

- Going back within ten minutes of a move corrects it, so a card dropped in the wrong column leaves
  no trace. Going on always adds to the history, because that's how someone fills in a job they
  applied to a while ago.
- The day they applied is today unless they say otherwise. It stays when the application moves back
  from an interview, and starts again when they hadn't sent it after all.
- What they planned to do before applying is done once they apply, and so is a step whose day has
  passed when they move on.
- The bookmark on a job takes it off the board only while there's nothing more in it. After that,
  removing it takes a question, because notes would go too.

The best matches leave out every job on the board. The agent's search leaves out the ones they've
applied to.

`applications/nudges.py` finds what slips: a letter or CV that's been ready for two days, one that's
been half done for five, an application from this week whose ad names somebody to write to, an
application without an answer after two weeks, an interview or an offer with nothing planned, a
saved job nobody touched for ten days, and an employer whose jobs they've turned down three times.
Today and the daily email show the three most pressing. "Not now" puts one off for 3 to 90 days
(`put_off`). When an email would help, such as a follow-up, it leads straight to it.

### Open applications

Someone can also write to an employer that hasn't advertised the work they'd like
([decision 30](decisions/0030-open-applications.md)). `applications/unasked.py` makes a job for it, which only
they see and which has no text. `jobs.unasked` holds the kind of work, and the skills that such jobs ask for. They
come from the employer's own ads for this kind of work, or else from all open jobs of the kind.

Those skills decide what comes first on the CV and in the letter. They're a guess, so no model that writes a
letter sees them, and no sentence about the employer may rest on them. What a letter says about the employer comes
from the notes about them and from the person. `letters/style.py` marks a sentence that speaks of an ad.

`jobs/visible.py` keeps these jobs out of every list, and they have no score. Deleting the application deletes
the job. The API is in `api/unasked.py`.

## Cover letters

A letter belongs to an application. `application_texts` has it with its tone, the person's own words
about the job, what they decided about single sentences, the steps of the writing and one earlier
version. What the checks find isn't stored: `letters/review.py` works it out whenever someone looks, so
a sentence is fine as soon as the profile backs it up.

Writing goes like this (`letters/write.py`):

1. `sources.py` picks up to 5,000 characters of the ad and 6,000 of the profile as numbered lines,
   and marks the must-haves that the profile doesn't show. Up to eight notes about the employer go with
   the ad. Name, email, phone number and links stay
   out, also from what the person wrote about the job. So do interests, references and all other
   sections with a heading of their own, which only our checks go by (decision 14).
2. `plan.py` settles what goes in: the work it opens with, what that work and the ad have in common,
   what else they've done, and the one gap to be open about, if there is one. Only rules, no model.
   When the ad says what it wants to read (`wishes.py`), that's in the plan as `ASKED`, and work that has
   to do with it comes first. Questions about the pay and the first day never get there. The page shows
   them to the person instead.
3. A model writes four paragraphs of plain text from this plan, two when the person wants a short
   letter, and five or six when the ad asks for a lot or allows two pages. The instructions show it two plans of other people and the letters that came of them, in the
   tone that the person picked. For their own tone they also say how the person writes.
4. `review.py` looks up every sentence and finds the lines it rests on. Two checks go over it.
   `claims.py` holds what it says about the person to the profile, and what it says about the employer
   to the ad and the notes. `private.py` finds what only the person can know, such as a childhood or a
   visit to the office. `style.py` looks for the phrases that make a letter sound like a machine or like nobody in
   particular.
5. Where only a part of a sentence doesn't hold, `shorter.py` cuts that part: ", so nobody waits" at the
   end, or "and Go" in a list. What's left has to pass every check in its place, and the cut may not take
   a number, a tool or a name along that was fine. A sentence that repeats another one goes as a whole.
6. What no cut puts right goes to a model again, with the reason: first to the one that wrote it, then to
   another one, and there's no third time. A new sentence is kept when it has fewer problems than the old
   one and still says the same thing. One that nothing backs up can also go. The checks from step 4 have
   the last word.
7. What's left is marked. The person says it's true, keeps it, takes it out, or has it written again
   the way they want it. Typos in what they wrote themselves are marked too (`reading/spelling.py`,
   decision 12), with a button for the right word.

`letters/store.py` keeps it all, for the web app and the agent. The writing runs in a task of
its own and stores every step, so the page can be closed. The letter from before stays until the new
one is done, and a change to an approved letter keeps the approved one as the other version. Nobody
can approve a letter while a claim in it is open, and only an approved one can be downloaded.

Someone who wants a choice gets two drafts. The second follows the same plan and begins with something
else: their closest work, or why they want the job. It becomes the letter and the first one the version
before it, so all that's needed for two drafts was there already. `/applications/[id]/compare` shows them
side by side, and `POST /texts/{id}/mix` puts a letter together from paragraphs of both.

The greeting and the goodbye go with the tone and come from code, like what stands at the top. A person
has 8 letters, 12 answers and 40 sentences a day, and two drafts are two letters.

What stands around the text is the person's: the subject, the address, a paragraph of their own and whether the
foot of the page lists what goes along. `PUT /texts/{id}/around` keeps it in a column of its own, so no draft
changes it, no check marks it and no model reads it ([decision 27](decisions/0027-what-stands-around-a-letter.md)).
`letter_for` in `typeset/store.py` puts it on every kind of file.

Models write letters in English, whatever the language of the ad. People can write their own in any
language. The checks only know English, so another language gets no marks, and the page says so.

### How someone writes

A letter can have one of five tones or the person's own (decision 19). `voice/` has what's needed for
that, and no model works in it:

| File | What's in it |
| --- | --- |
| `tones.py` | the five tones: what each sounds like, its greeting and goodbye, and six example letters |
| `suggest.py` | which tone suits an ad, and why |
| `measure.py` | what rules count in someone's own texts: sentences, short forms, questions, favourite words |
| `spelling.py` | British or American |
| `passages.py` | the two short passages of their texts that the writer gets to see |
| `voice.py` | what a writing model is told about a tone, whichever it is |
| `writing.py`, `store.py`, `files.py` | what the person chose or put right, and their texts |

`writing_samples` holds up to five texts, without the contact details in them, and `preferences.writing`
what the person said about their own way of writing. `GET /writing` has all of the page "How you write"
in one answer, and each change to it sends the whole answer again.

### What people tell about themselves

`profiles.stories` has up to 20 pieces that no CV has room for, each with a topic: what someone's proud of,
a mistake, what others say about them (decision 22). Rules choose where they go, and the checks take them as
true:

- `letters/stories.py` finds the one that has to do with an ad (`that_fits`) and those that a question is
  about (`that_answer`). `letters/ideas.py` has the pairs that share no word, such as "work closely with
  users" in an ad and "I like to watch people use it".
- The plan of a letter names it as `TOLD`, with the paragraph where it goes. Most letters have none.
- The outline for an interview question shows them as the person's own points, and no model is asked for that.
- Sentences about pay, permits and the first day are taken out before a model reads the rest.

### Questions from application forms

An answer is written, checked and approved like a letter, in the same table. It differs in this:

- `letters/questions.py` knows what only the person can answer: salary, start date, work permit,
  place, how they found the job, and questions about themselves. No model sees those. What the
  person types is the answer, without a check for anything but typos.
- The question counts as the employer's words, so an answer may take them up.
- When a form has room for 500 characters, the model is asked for 70 words, and sentences at the end
  go until it fits.
- A question about a quarrel, a failure, a weakness, plans or hobbies asks the person first, unless
  they've told such a story already (`to_tell_first`). They can keep what they write then for the next
  employer who asks. When something else is missing, the model asks for it instead of writing around it
  (`asks`).
- An approved answer is offered again when another employer asks the same. One that names the
  employer it was for isn't.

### Whole forms

`forms/` reads what an employer's form asks, without a model. `GET /applications/{id}/form` brings the
form behind an ad when its board is Greenhouse, Recruitee or Teamtailor. It's kept with the job
(`job_forms`) and read again after a week. When a board doesn't answer, it's asked again after three
hours, and an older form stays. `POST /applications/{id}/form` takes a pasted one and keeps nothing.

Either way `sorting.py` says who can answer: a model, only the person, a choice to pick, or the
profile. `limits.py` finds how much room there is, in characters or words, in four languages.

`POST /applications/{id}/questions` adds the ones somebody picked. The browser then asks for one answer
after the other (`useAnswerAll`), because the free models take a few questions a minute. It goes on
while people look around in the app, skips what they've answered meanwhile, and stops when no model has
time.

A form that wants only the person's own words gets no answers from a model. Why it works like this is in
[decision 26](decisions/0026-a-whole-form-at-once.md).

## Emails to employers

Everything that people write to an employer beside the form is an email on the application. Nothing is sent from
here. Decision 25 has the reasons.

| File in `outreach/` | What's in it |
| --- | --- |
| `purposes.py` | the nine kinds, which of them a model can make more of, and how long an answer takes |
| `situation.py` | what has happened so far: the job, the day they applied, the last interview and the next |
| `offers.py` | which email is worth writing now, why, and to whom |
| `people.py` | the people in the ad, those from interviews, and those the person has written down |
| `plain.py` | the email in plain words, with its subject, its greeting and its sign-off |
| `instructions.py` | what a model is told when it writes one |
| `store.py` | beginning one, who it goes to, and what follows once it's sent or wasn't sent after all |

An email is a row in `application_texts`, with a `purpose`, a `subject`, a `recipient` and the moment it was
`sent_at`. Writing, checks, edits and the version before are those of letters. What has happened so far goes to
the checks as lines of its own (`SO_FAR` in `letters/claims.py`), so "I applied on 3 December" has something to
rest on. Sentences that our own rules wrote need no second look.

`POST /applications/{id}/emails` gives the plain email at once. `POST /texts/{id}/draft` has a model write it,
as a stream like a letter's. `POST /texts/{id}/sent` says that it has gone out. The web app makes the address that opens
it (`composeHref` in `web/src/lib/outreach.ts`).

`employer_people` has whom somebody knows at an employer, under the same key as the employer's page. No model
gets a name, an address or a note from it.

## Employers

Each employer has a page with what's known about them, what the person adds, and the jobs there
(`/employers/[key]`). Decision 24 has the reasons.

| File in `employers/` | What's in it |
| --- | --- |
| `names.py` | one key for all the ways to write a name: "Example Oy" and "Example" |
| `register.py`, `wikipedia.py`, `search.py` | the places that are asked about a name |
| `pages.py` | the text of a page, and the links on it that are worth opening |
| `read_up.py` | the agent: look around, open a page, write notes, go on |
| `notes.py` | which notes hold. Each has the words on its page that it rests on |
| `store.py` | what one person sees: shared notes, their own, and those they've crossed out |
| `choose.py` | the few that go into a letter, by what they share with the ad |
| `service.py`, `ahead.py` | who may start it, and doing it behind the scenes once a job is saved |

`employers` has a row for each key, with what the register says and the steps of the last reading.
`employer_sources` are the pages and files. Those without a `user_id` are for everyone. `employer_notes`
hang on a source and go with it. A new reading puts new rows in the place of the old ones, so
`struck_notes` remembers what someone has crossed out by its words and not by its ID. Of public pages only
the notes are kept. Of a link or a file that someone adds the text stays too, because a letter may say more
of it than the notes do.

A reading is a stream like a letter is, and goes on when the page is closed. `reading_since` keeps two
people from starting one at the same time.

## CVs for one job

The CV is the profile without what someone keeps off it (decision 15). `cv/document.py` puts it in the
order employers expect, with studies first for someone who's still a student. For one job it also takes
a list of changes: a text in other words, the same things in another order, an entry this CV does
without, or one that's only on this CV. `application_cvs` has the changes of each application and what
the person said to them. The profile never changes.

Someone who asks for suggestions gets them like this (`cv/tailor.py`):

1. `rules.py` compares the profile with what the ad asks for. The skills it names go first, and
   those that the person has and didn't list join them. In each job the point that answers the ad
   best goes on top, and so does the best project. The rules offer to put on what's off the CV when
   nothing else shows a skill that the ad insists on. When the CV runs past two pages, or past the
   number the person chose, projects and certificates that have nothing to do with the ad can go.
2. A model writes a headline, a summary and up to five lines in other words. A line only counts when
   it brings a skill or a word the ad looks for.
3. The two checks from the letters look at every text. A line of the CV is held to what stands under
   the same job, so a tool from another job can't slip in.
4. What has a problem goes back to a model once, with the reason. If it still has one, it's left out.
5. Some things only the person can tell. Those changes come with a question, such as "Your profile
   lists PostgreSQL, but not here. Did you use it here too?"

`cv/store.py` keeps it all, and like a letter, the work goes on when the page is closed. What someone
accepted or skipped stays when they look again. A line is known by what it says on the profile or in the
version, so when it's edited on the profile, a change to it has no place any more and isn't shown.

The page at `/applications/[id]/cv` shows the CV with every change in its place. The files have only
what was accepted. Both come from the same function, so they can't say different things.

A person can look for changes 8 times a day. Without a job, `/profile/cv/pdf` gives the whole profile
as a CV.

A CV that isn't in English only gets the changes from `rules.py`, because a model would write its lines
in English (decision 13).

Someone who applies for several kinds of work can keep a version of their CV for each
([decision 28](decisions/0028-several-versions-of-a-cv.md)). A version is a list of changes to the profile, too, and
the changes for a job go on top of it:

```mermaid
flowchart LR
  profile[Profile] --> data[Version: data jobs] --> one[CV for one data job]
  profile --> backend[Version: backend jobs] --> two[CV for one backend job]
  profile --> three[CV for any other job]
```

| File in `cv/` | What's in it |
| --- | --- |
| `versions.py` | the versions someone keeps: making, changing and deleting them, and what a kind of work asks for most |
| `starts.py` | which version the CV for a job starts from |
| `layers.py` | a profile with a list of changes in it, two lists in one, and changes that follow their line |
| `by_hand.py` | what people change themselves, on a version and on the CV for a job |

`cv_versions` has the versions, and `application_cvs.version_id` says where a CV starts. A saved job without a
row of its own starts from the version for its kind of work. When it leaves "Saved", it gets a row, so that a
version made later doesn't change what went out.

`GET /profile/cv/noticed` says what a recruiter would miss in the CV, or stumble over
(`cv/noticed.py`). Only rules look at it, and each finding names the field on the profile page where it
can change. Decision 11 has the reasons and the guides they follow. Typos are among the findings
(`cv/typos.py`), and `POST /profile/cv/noticed/correct` puts one right everywhere it stands. Decision 12
says how word lists find them.

## Certificates and other documents

People keep certificates, diplomas, letters of reference and samples of their work here, and Landswell says
which of them a job needs. Decision 21 has the reasons.

```mermaid
flowchart LR
  file[PDF or photos] --> pages[Pages, upright]
  pages -->|a scan| ocr[Tesseract reads the words]
  pages -->|text| rules[Rules: kind, title, issuer, date]
  ocr --> rules
  rules -->|only when they can't tell| model[A small model]
  rules --> facts[Offers for the profile]
  rules --> pack[What goes along with one job]
  ad[The ad] --> pack
  pack --> out[One PDF, a ZIP file, or each by itself]
```

| File in `attachments/` | What's in it |
| --- | --- |
| `kinds.py` | the kinds, their words in four languages, and the names of the files |
| `pages.py` | what's on the pages, photos made into a PDF, and copies with a black bar on them |
| `recognise.py`, `words.py`, `dates.py` | what a document is, what it's about, who it's from and when it was written |
| `reader.py` | asks a small model when the rules can't tell |
| `facts.py`, `levels.py` | what it could add to the profile, and what a yes does |
| `asked.py` | which documents an ad asks for, how many pages they may have, and whether it wants all of it in one file |
| `advice.py` | what goes out, in which order, what's missing and where to get it |
| `pack.py` | the files for one application, with the letter and the CV |
| `service.py` | taking one in, covering, reading it again, deleting |

`documents/ocr.py` reads scans and photos with Tesseract, on the API's own server and within 20 seconds.
Nothing of a scan goes to a model, and neither does a file with an identity code in it
(`documents/identity.py`) or what looks like a letter of reference.

A file with up to 4 MB comes through the API. A bigger one goes from the browser straight to Storage, and
`POST /attachments/arrived` tells the API about it. Files that go out are streamed, because Vercel ends any
other answer after 4.5 MB (`api/files.py`). `applications.pack` holds what the person picked for a job. As
long as it's empty the suggestion counts, and it follows the ad and the documents.

What people make here themselves is in `sheets/`: a list of references, a sheet with their projects, or a text
such as a research plan ([decision 29](decisions/0029-other-documents-people-make-here.md)). No model sees any
of it.

| File in `sheets/` | What's in it |
| --- | --- |
| `shapes.py` | what stands in each of the three kinds, as the API and the database have it |
| `starts.py` | texts that employers ask for, and the headings they usually have, in four languages |
| `paper.py` | a document ready for `typeset/`, with what the profile says about each project now |
| `store.py` | making, finding and changing them, and which of them can go along with a job |

The table `sheets` holds their contents and no files. `typeset/store.py` puts the top of the CV on each, and the
PDF is set when somebody wants to see it. `sheets.application_id` and `company` say which job one was made for.

A document gives no facts away for good. `facts_in` compares it with the profile each time someone looks, so
an offer is gone once the profile says the same, and a yes that's taken back brings it up again.

## Interviews

An application can have several interviews, and what someone prepares belongs to the application. So a
second round starts with what the first one left. Decision 18 has the reasons.

| File in `interviews/` | What's in it |
| --- | --- |
| `invitation.py` | reads the day, the time, the place and the people from an invitation |
| `planned.py`, `calendar.py` | the interviews of an application, and the file for a calendar |
| `topics.py`, `duties.py`, `asking.py` | which questions are likely, why, what on the profile helps with each, and what to ask back |
| `wording.py` | a model words the questions, and each is held to the ad and the profile |
| `store.py` | keeps the questions, the notes on them and the practised answers |
| `speech.py` | a recording to words, with Whisper |
| `practice.py`, `coach.py` | the remarks on an answer: what rules can count, and what a model adds |
| `rights.py` | what nobody has to answer, for jobs in Finland |
| `day.py` | what's needed on the day. `typeset/` makes the PDF |

The questions are there within a moment, because rules choose them. The model's words follow a few
seconds later, and if every model is busy, the plain questions stay. When someone adds an interview the
scheduler does the same in the background, so the page is ready before they look
(`get_ready_soon`). Their order follows the kind of interview. When someone has them chosen again, the
ones they've written on, practised or marked stay.

What helps with an answer isn't stored. `outline_of` looks it up each time: the line of the profile that
comes closest, what they told another employer, and what only they can add. The question they were asked
at one employer comes up at the next, with their own notes on it.

When they meet in person, the page lists the documents to take along, and
`GET /applications/{id}/preparation/papers` puts the page for the day, the letter, the CV and those
documents in one PDF to print.

`interviews` holds the days, `interview_preps` how far the preparation is, `interview_questions` the
questions with the notes, and `interview_tries` the answers with their remarks. A recording is in none of
them. The interview itself is one of the things that Today, the board and the daily email show as coming
up (`emails/parts.py`), next to steps and last days to apply.

## How documents get set

Every CV and letter can be downloaded as a PDF, a Word file or LaTeX, and all of them look the way the
person chose at `/documents/design`. Decision 10 has the reasons, and
`api/landswell/typeset/README.md` lists the files.

```mermaid
flowchart LR
  cv[CV or letter] --> paper[Parts in their order]
  design[(preferences.document_design)] --> tex[One LaTeX file]
  paper --> tex
  tex --> pdftex[pdfTeX, twice when the pages need numbers]
  pdftex -->|a page too many| squeeze[A little less space]
  squeeze --> tex
  pdftex --> pdf[PDF]
  pdf --> pictures[Pictures for the preview]
  pdf --> text[What software reads]
  paper --> word[Word file]
```

- A design is a style and what someone changed about it (`typeset/design.py`). It's one per person, a
  column of their preferences, so exports, deletion and copies of the demo take it along.
- `POST /design/preview` sets the person's own CV or letter with choices that aren't saved yet, and
  returns each page as a picture. Somebody without a CV sees the made-up person's.
- `POST /design/reading` takes the text out of the PDF again, with the reader for the CVs that people
  upload, and counts how many skills, jobs and other parts are in it (`typeset/reading.py`). For forms
  that want text instead of a file it returns that as well, with every point in one line
  (`typeset/plain.py`).
- `GET /applications/{id}/pack/pdf` puts the letter, the CV and what goes along in one PDF
  (`typeset/pages.py`). Many forms and emails have room for a single file.
- `PUT /design/signature` keeps a signature for the end of letters, as outlines of the ink
  (`typeset/ink.py`), in a table of its own. The browser makes them, from what someone draws
  (`web/src/lib/ink.ts`) or from a photo of a signature on paper (`web/src/lib/trace.ts`). The photo
  never gets to the API. The outlines go into the PDF as they are, and into Word as a picture.
- Fitting (`typeset/fit.py`) has eight steps, each a little closer than the one before: less space,
  narrower margins, smaller type, and in the last three the skills run on in one paragraph. A CV gets
  the first one that takes no more pages than the person wants, and a letter always tries for one page.
  A last page that's nearly empty is saved without asking, if the first four steps can do it.
- Headings, dates and the names of languages come in the language of the CV or the letter: English,
  Finnish, Swedish or German (`cv/wording.py`, decision 13). A design can ask for another one, and it
  holds what someone calls a part of their CV instead, for each language. Dates can be in words or in
  numbers. `typeset/reading.py` finds
  headings that an employer's software may not know.
- Which jobs, projects and other entries are on the CV isn't part of the design. It's kept with each of
  them on the profile (`cv/entries.py`), and the page has a tick for each.
- `typeset/advice.py` suggests how many pages a CV should have. It looks at how long the CV is, how many
  pages the one they uploaded had, and how long they've worked.
- When a CV is too long for the pages someone wants, or only fits in small type, `POST /design/shorter`
  says what it could do without, and why (`cv/shorter.py`, decision 15). LaTeX tries how many of those have
  to go.
- A design can limit how many skills a CV names. `cv/skills.py` picks them: first those that the job asks
  for, then those that the most jobs, projects and studies show. `typeset/points.py` ends all points the
  same way.
- `GET /applications/{id}/cv/length` counts the pages of the CV for one job. The pages of an application
  ask for it after every change, and show it when it's there.
- pdfTeX comes with the API, because Vercel's servers have no TeX. It gets 20 seconds, an empty folder
  and none of our keys, and it can't start other programs.
- Only Word knows how many pages its file takes. When someone wants a certain number, LaTeX looks for the
  step that leaves a little room on them, because Word's typefaces are wider. `typeset/word.py` has the
  sizes and spaces of every style, and a test compares them with the LaTeX.
- A file is named so that people can send it as it is: `Mira-Lind-CV-Kaarnavene-Labs.pdf`
  (`documents/naming.py`). It has plain letters, numbers and hyphens only, because some forms stumble
  over anything else. A design says whether the employer and the job are in it.
- 300 previews and PDFs a day are plenty for a person, and too few to keep a server busy. A Word file
  can be downloaded even after that.

## The daily round

Once a day the scheduler looks for the few jobs that are worth someone's time (`scout/`), at the hour
they like. The first round comes as soon as they've said which jobs and places they want, so nobody
waits until the next morning. Decision 8 has the reasons.

```mermaid
flowchart LR
  tick[/internal/tick/] -->|whose hour it is| round[Round]
  scores[(matches)] -->|eight at most| round
  round -->|one question| models[Free models in turn]
  models --> check[Check each reason, add what's missing]
  check --> runs[(agent_runs)]
  runs --> today[Today]
  check --> emails[(emails)]
  board[(The board)] -->|dates and next steps| emails
  emails -->|SMTP| inbox[Inbox]
```

1. `candidates.py` takes the open jobs that score 55 or more and that the person hasn't saved, judged or
   been given by a round. A job is new when we found it in the last seven days and the employer listed
   it in the last fourteen. New ones get ten points on top for the order, and older ones need a score
   of 65.
2. `pick.py` asks a model once. It describes each job the way the agent sees it, with what the person
   has for it, and adds what they took up and turned down lately.
3. `check_notes` in `agent/answer.py` goes over the reasons and takes out what the ad and the profile
   don't say. `pick_by_rules` steps in when every model is busy.
4. `notes.py` adds what the person lacks for each job: a language, years or skills. That's arithmetic,
   and models got it wrong too often to leave it to them.
5. `round.py` stores the round as a finished run of the agent, with `scheduled` set, and writes the
   email. New jobs come first in both. `scouted_jobs` remembers who was shown what. A job that others
   were better than twice doesn't come up again.

`alert.py` looks for those who want to hear at once, every hour at most, and only after their first
round. A job counts when we found it in the last day, it was listed this week and it scores what they
asked for, 85 unless they change it. The same question to a model decides.

## Emails

| Email | When it goes out | What's in it |
| --- | --- | --- |
| Welcome | once, after the first sign-in | what to do first: the CV, the jobs, the first picks |
| Daily | in the morning, at the hour they like | the picks, what's planned for today and tomorrow, saved jobs that close soon, the next steps |
| Alert | within the hour | a new job that fits very well |
| Closing | the evening before a saved job closes | what's ready for it and what isn't |
| Interview | the evening before an interview | when and where it is, who's there, what to take along, what to get across, what to ask |
| Week | on Friday afternoon | what the week brought, what's still open, what comes next |
| Account | at once | the second step went on or off, or the account is gone, and what to do if that wasn't you |

Rules write all of them. A model has a part only in why a job was picked. Without anything to say
there's no email: the daily one needs a pick, a step for today or a last day to apply that's close, and
nobody gets a closing note about a job they've saved that same afternoon. Two more kinds go to whoever
looks after the app: one when something keeps failing, and feedback.

`page.py` turns the same description into HTML and plain text, with tables and inline styles, because
mail programs don't agree on much else. It looks like the app, in both themes. The logo is one picture
for everybody, so it doesn't tell us who has opened an email. A button only opens the app and never
changes anything by itself, because some mail programs open every link to check it.

An email is stored in `emails` before it's sent, under a key such as `daily:<person>:<day>`, so nobody
gets one twice. A task of its own hands it to the mail server and tries again when that's down. After
twelve hours it's old news and stays here. `send.py` tells a refused address, a refused password and a
server out of reach apart, and Settings shows people why nothing came.
A welcome or a message that our own wrong password held up goes out as soon as the server has taken another
email, for two weeks at most.

People choose the hour and the score in Settings, and each kind that comes back has a switch there. The
link that stops an email carries a token of their own and opens a page with a button. Gmail and others
show a button of their own, which stops that one kind with a single press (RFC 8058). It calls
`/emails/stop/<token>` on the web app's address, which hands it on to the API.

The two emails that Supabase sends, the invitation and the sign-in link, look the same
(`emails/sign_in.py`). They're pasted into its settings, as `docs/deploy.md` says.

People send feedback from their menu, with Ctrl+K or on a page that broke. It goes to `OWNER_EMAIL` with
the page they were on, their browser and the size of its window, and an answer to that email reaches
them (`api/messages.py`, `emails/message.py`). In the demo there's nobody to answer to, so it isn't
offered there. In the code it's called a message, because feedback already is what people say about a
job's score.

## Insights

The Insights page (`insights/`) says what the job market asks of someone, and how their own
applications are going. No model takes part.

`market.py` looks at the jobs within reach: in the person's places and line of work, at their level and
in languages they speak. A skill they lack doesn't put a job out of reach, because those skills are what
the page is about. Neither does pay below what they want. For each skill it has the scorer count again as if they knew it, and tells how many
more strong matches there would be. It does the same for languages. When someone asks the agent what
to learn next, the answer comes from here too.

`progress.py` goes by the history of each application. One that got an interview and then a no counts
as an interview. It also tells how many days employers usually took to answer, and which application
has waited longest.

`months.py` shows how things change from month to month: how many jobs came up in the kinds of work they
want, which skills are asked for more often or less, and how many ads in Finland name the pay. Ads are
deleted 90 days after they close, so the counts are kept in a table of their own, `market_months`, with
one row a month and nothing about any person. The scheduler counts the last three months again once a
day. [Decision 32](decisions/0032-months-side-by-side.md) says how it keeps a change in what we read from
looking like a change in the market.

Each number links to the list of jobs or applications it counts, made by the same rules.

## The demo

Anyone can look around without an account. `/demo` hands out a copy of a made-up person's job search
over the real jobs (`demo/`). Decision 9 has the reasons.

- Mira Lind builds backends in Tampere. Her profile, the employers she wrote to, none of which exist,
  and how far she got with each are in `story.py`, in days counted back from today. The scheduler puts
  it all in place every night (`stage.py`). The real jobs are scored for her like for anyone, and she
  has a daily round. A new version of her story goes in place right away, and her round is made again.
- A visitor gets a copy of all that and a token for it, for a day (`visitors.py`). They can move cards,
  settle a sentence in a letter, change the profile and download everything. There's room for 80 copies.
  When it's full, the oldest one goes, if it has had an hour.
- No model works for a visitor. What the agent does there is a recording of a real run on Mira's search,
  played back step by step (`reel.py`). When they say yes to a list of jobs, those land on their own
  board. `ahead.py` has the recordings made, one at a time and when the models have room. A run that
  should have asked before saving jobs and didn't isn't kept.
- They can watch a letter being written, too (`letter.py`). It's recorded the same way, with the steps
  of `letters/write.py`, and kept only when the checks find nothing in it. Playing it back goes through
  the same code as writing one (`written_by` in `letters/store.py`), so the letter ends up in their copy
  with its checks, and they can edit it, approve it or switch back to the one from before. There are
  twelve recordings: five tones and Mira's own, each with two beginnings. Hers comes from two texts in
  `story.py`.
- The two long questions on the same employer's form have a recorded answer each (`answer.py`), and a
  model goes through her CV for that job (`tailoring.py`). What these three share, such as how long a
  step stays on the screen, is in `playback.py`. The suggestions that rules make are worked out again for
  the visitor's own copy, so they fit what someone has changed on the profile.
- One goal of the agent is a letter. It lands on the visitor's board when the recording reaches the step
  that wrote it.
- Her next interview is always two working days ahead (`days.py`). Models have worded its questions and
  looked at two answers that she practised, once, the way they do it for everybody (`interview.py`). One
  of the two was spoken: a machine reads it out (`scripts/demo_voice.py`), and Whisper writes it down.
- She has four documents: a work certificate with a made-up identity code on it, a course, a letter of
  reference that's a photo, and a sample of her work for an ad that asks for one. They're PDFs in
  `demo/papers/`, made by `scripts/demo_papers.py`, and each says that it's made up.
- One of the made-up employers has notes, which we wrote (`KNOWN` in `story.py`), and Mira has added words
  of her own. Letters are written with them, the recorded ones too.
- Whatever needs a model, a file or an address answers with what to do instead (`not_in_the_demo` in
  `core/auth.py`).

## Someone's own data

In Settings people can download everything we keep about them, or delete their account.

`account/export.py` goes by the tables themselves, so a new table is in the file without anyone having
to think of it. What stays out is named there, such as the vectors and the token that turns emails off.

`account/deletion.py` begins with the files. Only the Storage API can delete those, with the person's own
token. If that fails, nothing else is deleted and they can try again. Then their row in Supabase's own
`auth.users` goes, and with it every row of theirs, because each table points at it. A token is good for
up to an hour longer, so the API also looks up whether the person is still there and answers 401 when
they aren't.

Once a week the scheduler makes an encrypted copy of what people have here and keeps it for five weeks in another
place (`backup/`). It gets each copy back and loads it into tables that vanish again, or it doesn't count as made.
Deleted accounts leave their number beside the copies, so none comes back with one. Decision 34 has the reasons, and
`docs/deploy.md` says how to go back to a copy.

A job that closed 90 days ago is deleted with all we worked out about it, unless it's on someone's board
(`jobs/cleanup.py`). The free database has room for about a year of ads.

## When something goes wrong

A page that breaks says so, and the menu around it still works. A request that ends in an error we
didn't expect gets an answer in the usual form, without any details.

The details go to Sentry, once it has an address (`docs/deploy.md`). By themselves its SDKs would also
collect headers, variables and what was in each request, and here that's people's CVs. So both apps
pick what leaves them: the error, the way through the code that led to it, the kind of page and the
browser (`api/landswell/core/report.py`, `web/src/lib/sentry.ts`). Errors like to quote what they
stumbled over, so what stands in quotes is left out unless it looks like a name in the code. In the
browser Sentry's code loads after the page, and what goes wrong before that waits for it.

Every task keeps its last error, and every call to a model its status. `tasks/trouble.py` goes through
them once a day: boards that haven't been read for a day, tasks that failed for good, models without a
single good answer, a weekly copy that's missing, a database that's almost full. What it finds goes to `OWNER_EMAIL`, about the same
trouble once a week.

It can't write when the scheduler stands still or the mail server turns it away. So a GitHub workflow
(`.github/workflows/watch.yml`) asks `/health/scheduler`, `/health/emails`, `/status` and the web app twice a
day, and GitHub tells the owner when one of them says no.

Anyone can see how it stands on `/status`. Every ten minutes the scheduler looks at seven parts, such as the job
boards and the models, and counts for each day how often each one worked (`status/`). The page is part of the web
app and asks the API from the browser, so it can also say that the API doesn't answer.

What happens without each of the services is tested by switching them off one at a time
(`tests/test_services_out.py`). `tests/test_attacks.py` goes through all routes as a stranger and as somebody else,
and sends each of them characters and numbers that no form would.

A second workflow (`robot.yml`) opens the demo in a real browser after each deployment and once a day.
It searches, sends the agent off, settles a sentence in a letter, watches one being written, moves a
card and downloads the file with everything in it. It adds a job from an ad and from a page of a made-up
site, and then looks at each page the size of a phone. Anything the browser complains about counts as a
failure too. The script is in `web/e2e`.

The video of the demo is made by a script as well (`web/film`). It walks through the live demo in a
browser and takes one picture after the other. In between it stops the page's clock, so the film runs
smoothly on a slow machine too. Someone starts it by hand on GitHub (`film.yml`) when the app looks
different from the last one. Then `pnpm film:publish` gets the new one ready for the site: a smaller
copy that older phones play too, the still that stands there before it starts, and the picture with a
button that the README and shared links show. The words below the film come from its subtitles.

## Models

`llm/router.py` holds a list of models for each kind of question and tries them in order.
All providers are asked for JSON that follows a schema, and the answer is checked against
it again. Every call is logged in `model_calls` with its status, tokens and time, never its
text. When a provider says how long to wait, the router leaves that model alone until then.
Settings shows what each model did for everyone in the last 24 hours, how much of its free plan
that is, and until when a full one rests (`llm/use.py`).

People can put a model of their own choice at the head of that list, for letters, for their CV, for
interviews and for the agent (`preferences.models`). It's one of the shared ones, any that
OpenRouter has, through an account of theirs (`model_accounts`), or one that they have a key for, at
one of 24 companies or at any other address (`model_connections`):

| File in `api/landswell` | What it does |
| --- | --- |
| `llm/own.py` | what someone has picked, their account, and whom to ask for them |
| `llm/catalog.py` | the models on offer: what a letter costs, how strong each is, who may answer |
| `llm/openrouter.py` | the key to an account, OpenRouter's lists, and what's been used |
| `llm/places.py` | the companies that people can bring a key from, and how an address is read |
| `llm/connections.py` | someone's keys and addresses |
| `llm/formats.py` | the three formats a model can speak, and what to change after a refusal |
| `llm/elsewhere.py` | asks a model at such a place, and finds out how it wants to be asked |
| `llm/errands.py` | questions to a model on someone's own computer, which the open page carries there |
| `agent/places.py` | the same for the agent, with its tools |
| `llm/trouble.py` | why someone's own model had no answer, in words for them |
| `core/sealing.py` | locks a key before it's stored |

When someone picks a model that they have a key for, `elsewhere.learn` asks it one made-up question. Each
refusal says what it doesn't put up with, so `formats.Learner` changes that and asks again. What worked
is saved with the pick as its `manners`. A model that changes its mind later is learned anew while it works.

In `web/`, `lib/models.ts` leads people to OpenRouter and takes them in again at `/settings/openrouter`,
and `components/models` has the list, the buttons and the form for a key. `lib/local-models.ts` finds
programs on the computer that someone sits at, and `LocalModels` in the app's frame takes questions there.

Decision 3 explains the choice of models, decision 4 what they do for the scores, decision 6 who writes
letters and who corrects them, decision 16 what happens with pictures, decision 20 how people pick
their own, decision 40 how they bring a key, and decision 41 how a model on their own computer is asked.

## Landswell from other assistants

Claude, ChatGPT and other apps can use Landswell for someone, through the Model Context Protocol. They find everything
from one address, `/mcp` on the site, which `web/next.config.ts` passes on to the API with the few others they need.

| Place | What it does |
| --- | --- |
| `assistants/apps.py` | which app it is: what it says about itself, and where it may have people sent back to |
| `assistants/access.py` | a yes, a code and the keys that follow, as OAuth 2.1 has them |
| `assistants/tools.py` | the twelve tools, and what they leave out of their answers |
| `api/oauth.py` | the addresses that assistants ask, in the words of the standards |
| `api/assistant_talk.py` | one message of an assistant, read and answered by the protocol's own library |
| `api/assistants.py` | the same from the person's side: who wants in, yes or no, who's connected |
| `/connect` in `web/` | the page where someone says yes or no |

Each message stands for itself, so any server can take the next one. The tools use the same search, board and checks as
our own agent and our own letters, and they ask no model. `assistants` has who's connected, `assistant_keys` the hashes of
their keys, and `application_events.done_by` which of them saved or moved a job. Decision 42 has the reasons.

## Limits

Everything runs on free plans, so a few limits keep one person or one script from using them up.

- Everyone gets so many letters, goals for the agent, explanations and so on per day. `db/usage.py`
  has the numbers and counts in the database, and Settings shows what's left.
- Once half of what the free models answer in a day is used, nobody gets more than an equal part of it
  (`llm/fair.py`, decision 35). Someone who has the models to themselves can use all of it.
- One address may ask for 600 things a minute, and one person for 240 (`core/limits.py`). Opening
  every page of the app in a row takes about 40. This is counted in memory, so each server counts on
  its own and starts from nothing.
- One address gets ten copies of the demo an hour, and each copy takes 500 changes.

Vercel's firewall stops a flood before it reaches the API at all: whoever sends more than 2,000
requests in ten minutes has to wait. `docs/deploy.md` says how that's set up.

Neither app can be shown inside another site. Pages load scripts from their own address only, and talk
to nobody but our API, Supabase and Sentry (`web/next.config.ts`). So if something in an ad ever got past
both rounds of cleaning, it couldn't load more code or send anything away.

## What comes later

| Milestone | Adds |
| --- | --- |
| M2 (done) | Job sources: public ATS feeds (Greenhouse, Lever, Ashby, Recruitee, Teamtailor), collected by a task queue in Postgres that Supabase Cron drives every minute |
| M3 (done) | CV upload to Supabase Storage, a profile read from it, what each job asks for, English versions of ads |
| M4 (done) | Matching: a weighted score with limits, pgvector similarity, the evidence behind each score, feedback, and ratings to measure the scores with |
| M5 (done) | The agent: OpenAI Agents SDK over the same models, with every step streamed to the browser, asking before it changes anything |
| M6 (live) | The applications board, cover letters, answers to forms and CV changes for one job, with Word files and PDFs. The agent can use all of it |
| M7 (live) | The daily round, emails and alerts, last days to apply, next steps on Today, and word to the owner when something keeps failing |
| M8 (live) | Insights, the demo, someone's own data, saved searches, adding an employer, limits, error reports, evals in CI and the first page |
| M9 (live) | The film, invitations that ran out, messages to the owner, and what the first testers find |
| M10 (live) | CVs and letters set in LaTeX, in five styles that people can change |

Since then it goes by steps, each with a [milestone on GitHub](https://github.com/theanasuddin/landswell/milestones):

| Step | Adds |
| --- | --- |
| 1 (live) | The name Landswell, new emails, names for files, what search engines need |
| 2 (live) | Any ad from anywhere: a link to any page, its text, a file or a picture |
| 3 (live) | Preparing for an interview: the invitation, likely questions, practice, and a page for the day |
| 4 (live) | Letters that sound like the person who sends them, and a choice of model |
| 5 (live) | Certificates and other documents, which of them to attach, and what people tell about themselves |
| 6 (live) | Knowing the employer: notes with their sources, and what people add themselves |
| 7 (live) | Every text an application needs: emails, whole forms, versions of a CV, other documents, open applications |
| 8 (live) | More places that jobs come from, and one job in several places |
| 9 (live) | Safer and tougher: weekly copies, a second step at sign-in, a fair share of the models, a status page |
| 10 | Easy to find |
