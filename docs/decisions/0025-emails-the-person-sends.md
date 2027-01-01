# 25. Landswell writes the emails, and people send them

Date: 2027-01-01. Status: accepted.

## Context

Much of an application happens beside the form. Many ads name somebody for questions. Some employers want the
application by email. After ten days of silence it's fair to ask, and a thank-you after an interview takes five
sentences. Most people don't write any of these, because it's hard to begin and nobody tells them when.

We had two messages like that, a follow-up and a thank-you, each in a dialog of its own. They had no subject to
change, no name in the greeting, and nothing about them was kept.

## Decision

An application has a card with emails. There are nine kinds (`outreach/purposes.py`): a question before someone
applies, the application itself, a note to the person in the ad, a follow-up, an answer to an invitation, a
thank-you, asking what decided it, taking an application back, and anything else.

Rules say which one is worth writing now, and why (`outreach/offers.py`): "You applied on Monday, and the ad
names Neea Turunen." Rules also write it (`outreach/plain.py`). They know the job, the day someone applied, the
last interview and the next one, and that's enough for a polite email of four or five sentences. So it's there
at once, also when every model is busy.

For some of them a model can do more: name the one piece of work that fits this job, or take up what the person
wrote down. It gets the plain email's facts as lines under SO FAR, and the checks for letters hold what it writes to
those, to the profile and to the ad. An email is short, so two rules differ. It may close with an ordinary
sentence, and it doesn't have to name the employer.

An email is a text like a letter is, in the same table. It can be changed by hand, sentence by sentence or by a
model again, and the version before stays. It isn't approved, because what comes after writing it is sending it.

## Sending

Landswell never sends one. A button opens the finished email in Gmail, in Outlook or in the mail program of the
device, with the address, the subject and the text filled in. The person presses Send there.

Then they say "I've sent it", and the rest follows: a line in the history, the application moves to "applied" when
the email was the application, and a day is planned to look for an answer. "It wasn't sent" takes all of that
back.

## People

An ad names people, an invitation does, and some somebody has met. `outreach/people.py` puts them together for
the greeting and the address. Whoever someone has written to stays on the page of that employer
(`employer_people`), and others can be added there with a note.

No model hears whom an email goes to, and none sees the people someone has written down. Rules write the
greeting and the sign-off around the text that comes from a model. People at an employer are only for the one
who wrote them down.

## Options we turned down

- Sending for people, through their mailbox or ours. Access to a mailbox is a lot to ask for, and an email to an
  employer that goes out by mistake can't be taken back.
- A draft as a file (`.eml`) with the CV in it. The new Outlook opens such a file as a message that has arrived,
  and Gmail doesn't open it at all. So the files are listed beside the email, with their proper names.
- Looking up addresses, or guessing them from a name and a website. Who wants to be written to is in the ad.
- A model for every email. "Yes, Tuesday at one suits me" needs none, and is there at once without one.

## What it means

- We only know that an email went out when somebody says so.
- Long emails don't fit in an address bar. Ours are short, and there's a button to copy the text.
- A follow-up is offered after ten days, and again a week after the last email. A note to the person in the ad is
  offered for a week, and a thank-you for four days. After that they can still be written, but nobody is told to.
- People can have 12 emails a day written by a model. The plain ones don't count.
- In the demo emails are always plain ones.
