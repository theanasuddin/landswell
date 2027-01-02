# 41. The open page asks models on someone's own computer

Date: 2027-01-02. Status: accepted.

## Context

Some people run a model on their own computer, with Ollama, LM Studio or a program like them. It costs nothing and
nobody else reads the texts. But letters are written on our server, and that can't reach a laptop behind a router.

Editors have it easier, because they run on the same computer as the model. We have a web page there.

## Decision

The page that's open carries the questions. When our server wants to ask such a model, it puts the question in a table
(`model_errands`). The page looks for it, asks the program at `http://localhost`, and brings back what it said. Then
the row is deleted. Everything else stays on the server: the plan of a letter, the rules that check each sentence, and
who takes over when nobody answers (`llm/errands.py`, and `lib/local-models.ts` in `web/`).

Questions and answers are locked while they wait, like the keys. A page only gets those of the person who's signed in, and
it only asks the programs that they've connected in that browser. Whatever our server says, it never goes to another address.

The page looks for questions while something is being written, and not all day. It says every ten seconds that it's still
at it. If it's closed, another page can have the question after 20 seconds. If there's none, a free model takes over, and the
person hears that Landswell has to be open on that computer.

Three things can be in the way, and the page tells them apart before anything is saved: the program isn't running, it
doesn't let web pages in, or the browser doesn't. For the second one it shows what to run on Windows, a Mac or Linux.

When somebody picks a model, we also ask the program how much it can read at once. Ollama gives most computers 4,096
tokens and silently drops the beginning of anything longer, so a letter would be written without its instructions. With
less than 8,000 tokens, or 16,000 for the agent, the model isn't taken and the person hears which setting to change.

A laptop is slower than a data centre, so these models get up to four minutes for a letter. Thirty seconds of it are kept for
the free model that takes over when that isn't enough.

## Options we turned down

- A tunnel from the computer to the internet, such as ngrok. It opens the model to anyone who finds the address, and it's
  one more program to trust. Whoever has one already can add its address with "Any other address".
- A small program of ours to install. People would have to trust it with their computer, and we'd have to keep it working on
  three systems.
- Writing the letter in the page. The plan, the checks and the corrections would have to exist twice, in two languages.
- A connection that stays open, such as a WebSocket. Our server stops after five minutes, and a question waits half a
  second in the table at most.

## What it means

- Nothing that happens while no page is open uses such a model.
- Safari doesn't let web pages reach programs on the same computer. Chrome asks for permission once, and Edge and Firefox
  work too.
- Our server still sees the texts, as it puts the questions together. What changes is that no other company does.
- The tests play Ollama. Each program and each browser has its own rules about who may ask, and they change.
