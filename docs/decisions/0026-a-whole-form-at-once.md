# 26. Rules read an employer's form, and a model answers what's picked

Date: 2027-01-01. Status: accepted.

## Context

Nearly every application ends in a form, and few forms are satisfied with a CV. They ask why someone wants the
job, how long they've used Python, what they'd like to earn and where they live. Landswell could answer one
question at a time, which people had to copy over with its limit. A form with five of them took five rounds.

We looked at the forms of nine employers on Greenhouse, one on Recruitee and six on Teamtailor. Most ask for
years of experience, pay and notice in a line each. One or two questions want a few sentences. The rest are
names, links, files and choices.

## Decision

Where a job board shares its forms, Landswell reads the one behind an ad as soon as somebody has the job on
their board (`forms/boards.py`):

- Greenhouse has the questions in its public feed for each job.
- Recruitee has them in the feed of an employer's ads.
- Teamtailor has a page for each form, which its robots.txt allows.

From anywhere else people paste the form. They can copy the whole page, and `forms/pasted.py` takes it apart:
which line is a question, which one a limit, a choice, a button or a heading.

Rules then sort what it asks into four kinds (`forms/sorting.py`):

- **Written** questions, which a model can answer from the ad and the profile.
- **Yours**, such as pay, the first day, permits and personal matters. They're listed with the reason why we
  leave them to you, and no model sees them.
- **Choices** to pick there.
- **Details** such as a name or a city. What's on the profile stands beside them, ready to copy.

What the form insists on is ticked, and so is what asks for more than a line. One press adds the questions, each
with its limit, and a model answers them one after the other. Each answer goes through the same checks as
before, and someone approves it before they copy it.

A form is the same for everybody, so it's kept with the job and read again after a week (`job_forms`). Pasted
text isn't kept.

## Forms that want no AI

Some employers write it into the form: "I agree to use only my own words in this application." When we find such
a line (`letters/wishes.py`), the card quotes it and offers only a box for the person's own answer. The checks
still look for typos and count the characters.

## What a form tells the rest

The card "What to send" knows now whether the form has a place for a cover letter and whether it insists on one.
It also says which other files the form takes, such as a portfolio.

## Options we turned down

- Ashby. Its forms come from an address that its robots.txt closes to programs. Many of our ads are there, so
  it's a pity.
- Lever. Its robots.txt asks for content to be used for searching, and leaves open whether this is that. We don't
  read its forms.
- Opening any form from its link. Most need a browser with scripts to show anything.
- A model that reads the form. Rules do it in a few milliseconds, cost nothing, and a form can't talk them into
  anything.
- Filling in the employer's form, or sending it. Nothing goes out for a person, and many forms turn programs away.
- All answers in one question to the model. Nobody would see anything until the last one is written, and an answer
  that fails its checks would hold up the others.

## What it means

- The browser asks for one answer after the other, so the tab has to stay open until the last has begun. If it's
  closed, a button offers the ones that are left.
- Twelve answers a day is the limit for everybody, and a long form can use half of it.
- We get a pasted form wrong now and then. So people see what we found before anything is added, and can change
  each question and its limit.
- In the demo one made-up employer has a form. No model writes there, so visitors type their answers.
