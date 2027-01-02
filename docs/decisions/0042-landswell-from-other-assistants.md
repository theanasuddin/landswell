# 42. Claude and ChatGPT use Landswell through one address

Date: 2027-01-02. Status: accepted.

## Context

Many people already pay for an assistant such as Claude or ChatGPT, and they'd like to use its models for their
applications. We can't use that subscription here. Anthropic doesn't let other apps sign people in with it, and OpenAI
keeps its button for partners. A key is billed separately, and decision 40 covers those.

It works the other way round. Assistants can use tools on other sites through the Model Context Protocol (MCP), and the
person's own subscription pays for the thinking.

## Decision

Landswell has one address for assistants, `/mcp` on the site itself. The web app passes it on to the API. Behind it are
twelve tools (`assistants/tools.py`). Seven of them look: jobs, ads, the profile, the board, missing skills, what a
letter needs, and what's written already. Five change something: save a job, add one, move one, and keep a letter or an
answer. None of them asks a model of ours.

A letter from an assistant gets the same greeting, the same goodbye and the same checks as one of ours. The assistant
hears which sentences say more than the profile does, and can put them right. Either way it's a draft until the person
approves it. No tool sends or deletes anything, and the history of an application says which app saved or moved it.

What no model may see stays with us here too: how to reach the person, their name, sections and files of their own, what
they want to earn, and the people they'll meet. A letter that's read out loses all of that first.

An app gets in with OAuth 2.1, as the protocol asks. The person gives it the address, and it brings them to `/connect`.
That page says what the app calls itself, which site it takes them back to, and what it will see. A switch decides whether
it may change things. An app's name is only what it says about itself, so the site stands beside it.

Claude and ChatGPT describe themselves in a file on their own site, and its address is their ID. We read it once a day.
Programs that have no such file register with us first. An app gets sent a code only at an address that it named before.

It swaps the code for a key that lasts an hour, and for a second one that gets it the next. The second one works once. If
it comes back later than a minute after that, somebody else has it, and the app is out. We keep hashes of keys only.

## Options we turned down

- The sign-in server that Supabase has for this. Its keys would open our whole API, and the demo's rules and the limits
  of each route would be all that stands between an assistant and the account.
- A key to copy from the settings. It's easier to build, but Claude and ChatGPT don't take one, and people paste keys
  into the wrong places.
- Letting assistants start our own models. They'd use up what everyone shares, and they write well themselves.
- Tools for emails, for interviews and for CVs. They may come. Whom an email goes to and whom someone will meet mustn't
  reach a model, so each of these needs its own thought.

## What it means

- What an assistant reads goes to the company behind it, by the terms that the person has with that company. The page where
  they say yes tells them so, and so does the privacy page.
- An ad is somebody else's text, and it can try to give an assistant orders. All it could reach here is the board: drafts,
  saved jobs and stages. All of that can be undone.
- The site's address is part of every connection. If it changes, the old one has to go on answering at `/mcp` without
  sending anyone elsewhere, or people have to connect again.
- An assistant can ask 400 times a day for one person.
- The tests go through it with the protocol's own client, in its newest version and in an older one. Claude and ChatGPT
  themselves can only be tried on the live site.
