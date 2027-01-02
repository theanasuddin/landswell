# 39. Two models at Azure step in, and people say who may read their texts

Date: 2027-01-02. Status: accepted.

## Context

Groq's free plan answers a hundred questions a day for each model, and Cloudflare's runs out after a few
letters. On a busy day people have to wait until the next one.

GitHub's Student Pack comes with 100 dollars a year at Microsoft Azure. That buys no new models: a student's
account has no room for the latest ones from OpenAI, Anthropic or Mistral. It does have gpt-oss-120b, which
already reads CVs and runs the agent here, and GPT-4.1 mini, which can also look at pictures.

Microsoft trains nothing with what it gets. Unlike Groq it runs a filter that looks for misuse, and its staff
may read a text that the filter flags. Not everybody will want that for their CV.

## Decision

Both models join the lists in `api/landswell/llm/router.py`. Groq is still asked first wherever it can be, because
it keeps nothing. gpt-oss-120b at Azure is next in line for the work that Groq's copy does. Letters go to GPT-4.1
mini only after both copies of Qwen, which writes more like a person.

They may cost 20 cents a day, all people together. We count the tokens of each answer ourselves, and when the
day's money is spent both rest until midnight UTC. That's 73 dollars a year, so some is left for the unexpected.
Putting ads into English doesn't use them: there are many ads, and nobody waits for one.

In the settings there's a switch for each company that runs shared models. Nothing of a person's goes to one that
they've switched off. The router checks that before every question, so a new feature can't forget it. Someone who
has a model of their own can switch off all of them.

## Options we turned down

- Azure in front of Groq. It's nearly as fast and has no daily limit worth mentioning, but it costs money and may
  keep a text.
- A budget alert in Azure's portal. It writes an email after the money is gone.
- One switch for "only the strictest". People know company names, and a name says more.

## What it means

- Without `AZURE_API_KEY` and `AZURE_ENDPOINT` nothing changes.
- GPT-4.1 mini leaves on 14 April 2027 and gpt-oss-120b on 15 September. The code knows both days and stops asking,
  and by then something else should be in its place.
- Whoever switches off Cloudflare gets scores that don't compare the meaning of texts, as only Cloudflare makes
  the vectors for that.
- Everyone's part of the shared models ([decision 35](0035-a-fair-share-of-the-models.md)) counts the money at Azure
  as a fourth model.
