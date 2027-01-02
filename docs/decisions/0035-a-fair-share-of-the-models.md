# 35. Everyone gets an equal part of the free models once they run short

Date: 2027-01-02. Status: accepted.

## Context

The free models answer a few hundred questions a day for the whole app. Each person has limits of their own, such as eight
letters a day. Still, three people who use all of theirs would leave nothing for the fourth.

Lower limits for everyone would fix that, and would take something away on all the days when only one person is here.

## Decision

Nothing changes until half of a day's questions are used. From then on nobody gets more than an equal part
(`api/landswell/llm/fair.py`). It counts whoever asked a model for something in the last three days.
With four people here, each may use a quarter. Whoever is over it waits until enough of their questions are more than
a day old, because that's how the provider counts as well.

The app says so in plain words, with the time when it goes on. Settings show how many people share the models and how
much of your part is used.

Someone with their own account at OpenRouter pays for their own models, so those don't count.

## Options we turned down

- Waiting lists. People would sit in front of a page for something that may not come today.
- Lower limits for everyone, for the reason above.
- Counting everybody who has an account. Most testers won't be here on a given day, and the parts would be too small.

## What it means

- Alone, you can use all of it.
- The part only covers what people ask for. Reading new ads goes on in the background and has its own room.
