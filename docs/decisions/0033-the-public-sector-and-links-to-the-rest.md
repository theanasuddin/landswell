# 33. The public sector's job sites are read, and the other sites get a link

Date: 2027-01-02. Status: accepted. It goes on from decision 31.

## Context

Decision 31 brought in two job sites and left the Finnish ones out, because their terms don't allow programs or
because we knew of no feed. Two things have changed.

The state and the municipalities are large employers of people in IT, data and AI, and they advertise on sites of their
own: [Valtiolle.fi](https://valtiolle.fi) and [Kuntarekry](https://kuntarekry.fi). Both run on the same service. Its
guide for employers explains how anyone can read a list of jobs there as a feed: search on the site and put
`format=xml` or `format=rss` behind the address. That works without an account, and the `robots.txt` of both sites lets
programs in.

And for the sites that we can't read we had planned a live search: ask them while someone waits, show what they
answer, keep nothing. The candidate was [JobCrawls](https://www.jobcrawls.com), which gathers ads from Finnish job
boards. Its terms say that the ads aren't for passing on and that its interface mustn't feed another collection of
jobs, and its `robots.txt` shuts programs out of that interface.

## Decision

Landswell reads Valtiolle.fi and Kuntarekry.

- The feed has everything that's open, in pages of 48: some 300 ads of the state and 1,500 of municipalities and
  wellbeing services counties. Each reading goes through all of it and keeps the jobs in software, data, AI and IT, by
  the title. Where the title doesn't tell and the field of work is IT, an ad that asks for three skills we know comes
  in too.
- That's many pages, so the two are read twice a day and not every four hours.
- Ads in Finnish come in as well as those in English. From Sweden we take only English ones, because there are
  thousands. Here there are a few dozen, and many of our people live in Finland and read some Finnish. Those who don't
  see "Ad in Finnish" on the card and can filter by it.
- What stands beside an ad there, such as the pay and the person to ask, goes under it with a heading. The same rules
  read it as in any other ad.
- An ad that's missing from the list is gone once it has been missing twice. The list moves while we read it, and an
  ad can slip from one page to the next.

The other sites get a link. On the Jobs page and on the page for adding a job there are twelve of them, among them
LinkedIn, Duunitori, JobTeaser, Job Market Finland and Jobly. Each opens its own search with the words and the town
filled in where the site takes them. From there an ad comes back with its link, its text or the button for the bookmarks
bar. Nothing is copied and nobody's terms are broken, and it costs nothing.

## Options we turned down

- The live search through JobCrawls, for the reasons above.
- Jooble's interface. It needs a key that someone has to ask for, and its answers have only the first lines of an ad.
- The JSON that the two sites' own pages use. It's smaller, but nothing says that it's meant for others, and it comes
  without the ads.
- Searching the feed for a word like "data". The search looks at whole ads, so it finds some 250 on Kuntarekry, most of
  them for nurses and teachers.

## What it means

- Finnish titles of the public sector have to be understood. "Erityisasiantuntija (tietohallinto)" says what the work is
  after the title, and "IT-ratkaisupäällikkö" is one word. The rules in `reading/roles.py` know these now, which also
  helps with Finnish ads of other employers.
- An address on another site can change without a word. The links are in one file, `web/src/lib/other-sites.ts`.
