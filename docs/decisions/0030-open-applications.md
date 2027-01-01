# 30. An open application stands on a job that the person makes up

Date: 2027-01-01. Status: accepted.

## Context

Many jobs never turn up on a board. Work in Finland calls it the
[hidden job market](https://www.workinfinland.com/en/why-finland/working-in-finland/labour-market/discover-secrets-of-finland-hidden-job-market/),
and the usual advice is to write to the employer anyway. Finnish has a word for it, *avoin hakemus*.

Everything in Landswell begins with an ad. The CV begins with the skills in it, a letter is held to the ad and
the profile, and a file is named after the employer in it. Without an ad there was no way in.

## Decision

Someone says which employer, picks a kind of work, and can add a title and a place. That becomes a row in `jobs`
which only they can see, with no text. Its column `unasked` says what it's for. The rest of the app finds a job
and works as before: the board, the letter, the CV, what to send, emails and interviews.

[Duunitori's advice](https://duunitori.fi/tyoelama/avoin-tyohakemus) is to name the work, the skills and the
reason for this employer. Each of them has its place:

- The work is the kind they picked. It stands on top of the letter: "Open application: Data engineering".
- The skills come from real ads. When the employer has ads for this kind of work, it's what at least half of them
  name. Otherwise it's what three in ten of all open jobs of the kind name, when there are eight or more. They decide
  what comes first on the CV and in the letter, and the page shows them with their source.
- The reason comes from the person, and from what's known about the employer. Before a letter gets written, the page
  asks for it, and says so when nothing is known about them.

What such jobs usually ask for is a guess about this one. So the model that writes the letter never sees it, and
no sentence about the employer may rest on it. Another check looks for words such as "your ad" and "this position".

It has no score, and it isn't among the jobs, in the matches or in the numbers under Insights. There's one for
each employer and kind of work. Asking for the same again opens the one that's there, and deleting the application
deletes its job.

## Options we turned down

- An application without a job. Nearly every table and page joins the two, and each would have needed a second way.
- Having a model write an ad to go by. It would look like something the employer said, and the checks would take it
  for one.
- A list of employers worth writing to. We know who has open jobs, and nothing about who would hire without one.
- Scoring it. A score compares a profile with what an employer wants, and here nobody has said.
- Sending it. Nothing is sent for the person (decisions 5 and 25). The email opens finished in their own mail, and
  a person at the employer, if they know one, gets it.

## What it means

- Whatever reads the text of an ad has to cope with an empty one, and with words for a case without an ad. On the
  server that's `Grounds.unasked` for texts and `Asked.unasked` for a CV. In the web app it's `useWithoutAnAd()`.
- The title is a kind of work and not a job title. Rules that look at titles get "Backend development".
- Each one counts as an added job, 20 a day.
