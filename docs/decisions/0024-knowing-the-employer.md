# 24. An agent reads up on an employer once, and everybody's letters use the notes

Date: 2027-01-01. Status: accepted.

## Context

The first thing people are told about cover letters is to say why this employer. Ours couldn't. All a model
had was the ad, and the ad says what the job is. So the line about the employer was something that the ad says
about itself, turned around, or it was left out.

What's missing is on the employer's site: whom they work for, what changed last year, how a team of theirs
spends a Friday. People who have the time read that before they write. For the tenth application nobody has
the time.

Some of it is on no page at all. A recruiter said something on the phone, or a friend works there.

## Decision

Each employer has a page with short notes. A note is one sentence about them, with its source, a date and the
words on the page that it rests on.

An agent writes them (`employers/read_up.py`). It looks in the Finnish business register, on Wikipedia and in
a web search at the same time. From these and from the addresses in the ads it knows the employer's own site,
and opens that. A model writes notes about the page and names the links it would like to open next. That goes
on for five pages or 75 seconds.

Rules hold each note to its page before it's kept (`employers/notes.py`):

- Its quote has to be on the page, letter by letter.
- Every number in it has to be in the quote. 2,5 miljoonaa is 2.5 million, and 25 million is something else.
- Names of companies, places and tools have to be on the page.
- No people by name, no contact details, and nothing that could be said of any employer.

Notes from public pages are for everyone who looks at the same employer. So it's read up on once, for three
months, and not once for each person who'd like to work there. What somebody adds is theirs alone: a few words
of their own, up to twelve links and files, and the notes that are crossed out on their page.

Whatever writes about an employer gets the notes: letters, answers to forms, the questions for an interview
and the agent that looks for jobs, which has a tool for it now. Rules pick up to eight that have to do with the
ad (`employers/choose.py`), the person's own words first. The checks know them as well. What a letter says about
the employer has to be in the ad or in a note, or it gets a mark. What it says about the person still needs the
profile. "I've heated 40 pools" doesn't hold because the employer has done that.

When someone saves a job, the scheduler reads up on its employer behind the scenes, if nobody has yet. It opens
two pages, and it does that for 25 employers a day at most.

## Who hears what

The register, Wikipedia and the search hear the name of the employer, and nothing about who's asking. What
people write themselves goes to the models that write their letters, like the rest of their profile does.
Sentences about pay or a permit stay here, as everywhere else.

What the register says is for the person alone, and no news to the employer. A bankruptcy or a restructuring
stands at the top of the page as a warning. None of it gets into a letter.

## Options we turned down

- Having the model that writes the letter search the web by itself. It would read up again for each draft, and
  nobody could say where a sentence is from.
- Notes without quotes. A small model can make 25 million of 2,5 miljoonaa, or name a tool that the page
  doesn't have. With the words beside it, a rule sees that, and so does a person.
- LinkedIn, Glassdoor and the like. They turn programs away, and we don't go around that.
- Sharing what people write, such as what a recruiter told them. It's for them to tell.
- A search of our own. Tavily takes questions without an account, with a limit that it doesn't name. With a
  free key it's 1,000 a month. When it doesn't answer, the other places are still there.

## What it means

- Employers go by their names. "Example Oy" and "Example" are one, and two companies with the same name
  share a page. A town or a website in the register tells them apart when it can, and a page about another firm
  gives no notes. What slips through can be crossed out.
- Somebody could try to write on an employer's page for others, with an ad that they add themselves and a link
  in it to a site of theirs. So an address from an ad comes after those that the register and Wikipedia name,
  and it only counts when the employer's name is in it. What a page tells a model to do is a part of the page.
- An employer with no site, no article and nothing in the register has an empty page. Then there's the field
  for what people know themselves.
- People can have eight employers read up on a day. Links and files count as well.
- In the demo nobody reads. One of its made-up employers has notes that we wrote.
