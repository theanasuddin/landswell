# 40. People can bring a key from any company, or a server of their own

Date: 2027-01-02. Status: accepted. Replaces two of the options that [decision 20](0020-people-pick-a-model.md) turned
down: a field to paste a key into, and an account at each company.

## Context

People who want a strong model could connect an account at OpenRouter, and nothing else. Many have a key already, from
OpenAI, Anthropic or Google, or through a university that runs models itself. They'd have to open one more account and
pay a second time for what they have.

Other programs solve this with a list of companies and a field for a key. GitHub Copilot and the editors take a key from
any of the large ones, and an address for everything else.

## Decision

"Add a key" in the settings lists 24 companies, with the country of each and a link to the page where it hands out keys.
Below them is "Any other address", for a gateway, a university or a server at home. People paste a key, pick a model from
the list that the company gives us, and say what it should do.

Nearly everything in this field speaks one of three formats: OpenAI's chat completions, OpenAI's Responses, or
Anthropic's Messages. The app speaks all three (`llm/formats.py`). For each company it knows which one to use, and for
another address people can say it, or leave it to the app to find out.

Models differ in what they put up with. One refuses a temperature, one wants another name for the limit, one can't keep
to a schema, and GPT-5.6 refuses tools unless it's asked in the newer format. A list of these would be out of date within
weeks. So the app asks each model one made-up question when it's picked, reads the refusal, changes that one thing and
asks again. What worked is saved with the pick. For the agent the model also has to call a tool and use what comes back.
Somebody hears right away when a model can't do the work, and not in the middle of a letter.

The key gets locked like the one from OpenRouter, opens for one person only, and is never shown again. It isn't in the
file with someone's data either.

An address that people type is a way into other people's networks. The app takes only https, looks up the name itself,
refuses every private address, connects to the one it checked and follows no redirects. One person gets 40 tries an hour,
so nobody can go through keys or addresses with it.

OpenRouter stays first in the list. It's the one place where we can tell which companies keep nothing, and it needs no key
to copy. For all others the page says that it's between the person and the company what happens to a text.

Everything else from decision 20 holds: a free model takes over when somebody's own can't answer, they hear why, and the
same rules check every sentence.

## Options we turned down

- A library that talks to all of them, such as LiteLLM. It brings a large list of models and prices that ages, and it
  would make its own connections, past the check of addresses.
- Signing in with a subscription to ChatGPT or Claude. OpenAI offers it to a few partners, and Anthropic's terms forbid it
  to other apps.
- GitHub Models. It closed in July 2026.
- Prices for each model. Most companies don't give them in their lists, and a wrong price is worse than none. The strength
  of a model is shown where its name is one that we know from OpenRouter's list.
- A list of what each model can do. The app would have to know about a new model before people could use it.

## What it means

- A new model works on the day it comes out, as long as it speaks one of the three formats.
- A company that changes its address or its page for keys needs a change in `llm/places.py`. The tests play all the
  formats, but not the companies themselves.
- Each pick costs the person one to a few short questions.
- Someone can have ten accounts at most.
