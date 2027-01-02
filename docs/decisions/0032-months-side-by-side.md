# 32. Months are compared only where the comparison is fair

Date: 2027-01-02. Status: accepted.

## Context

The Insights page shows what jobs ask for today. People also want to know where it's going: whether there are more
jobs in their field than last month, and which skill is worth starting on. We have the ads of every day since 21
December 2026, but ads go 90 days after they close, and three things can look like a trend without being one:

- We add employers. Nine came in January 2027, and two job sites with the ads of many more.
- Most kinds of work have a few dozen ads a month. When two more of them name a skill, its share jumps.
- The month that's running has fewer jobs than the last one, because it isn't over.

## Decision

The counts of each month go into a table, `market_months`: how many jobs came up on each board, how many ads ask for
each skill, and how many name the pay. It holds no ads and nothing about people, so it can stay for good.

- A month counts the jobs that came up in it, by the date on the ad. Ads without a date don't count on the first day
  we read a board, because all of them would seem to be new.
- The number of jobs covers only the boards we've read for all the months on show. One that joins within a month of
  the first one counts too, since it still brings most of what it had then. The card says how many there are.
- Skills are compared by their share of the ads, and only between months with at least 50 ads. A change has to be four
  points or more, and too large to be chance more often than one time in a hundred.
- Kinds of work go by the groups on the Jobs page, such as "Data and AI". A single title seldom has enough ads.
- The running month says "so far".

Until there are two such months, the card says what it will show.

## Options we turned down

- Months before December 2026. We only know those of their ads that were still open when we began, so each month back
  would look emptier than it was.
- A line for every skill. Most lines would go up and down by chance, and people would read something into it.
- Keeping the ads for longer. The free database has room for about a year of them, and the counts are all we need.
- A forecast.

## What it means

- What's counted is settled when a month is three months old. A new way of counting only shows from then on.
- When a board goes silent, its jobs leave the chart for every month, so it doesn't look like a fall.
