# 27. What stands around a letter comes from the person

Date: 2027-01-01. Status: accepted.

## Context

A letter had a fixed frame. Its subject was "Application for" and the title of the job, and it was addressed to
the employer. Some ads give a reference number to quote, and some employers want a street and a name on the page.
Many ads also ask what you'd like to earn and when you could start. No model answers those (decision 23), so people
were told to add them, and had to do it in the text that our checks and the next draft go through.

## Decision

A letter has four things around its text that only the person fills in:

- A subject line. Without one it's "Application for Backend Developer", in the language of the letter.
- Up to five lines for the address.
- A paragraph of their own. It goes in before "Kind regards", exactly as typed.
- A line at the foot that lists what goes along. The names come from "What to send", so they always match it.

They're kept apart from the text (`application_texts.around`). A new draft, the other version or a change to the
text leaves them as they are. No model reads them and no check marks them, and a letter that's approved stays
approved when they change. They're on the PDF, in Word, in LaTeX and in the text that gets copied.

The reminder on "What to send" about pay and the first day reads the letter with that paragraph, so it's gone once
someone has answered there.

## Three smaller things

- The dates on a CV can be in words or in numbers. English has "Aug 2024" unless someone picks "08/2024", and
  Finnish has "8/2024" unless someone picks "elokuu 2024".
- "What to send" says when the letter names something that the CV for this job leaves out, such as a project.
  Someone who reads both would look for it.
- Under a heading of one's own there can be things with a place, dates and points, such as a seat on a board
  (decision 14).

## Options we turned down

- A paragraph that the checks go through as well. They hold sentences to the profile, and what someone would like to
  earn isn't there.
- Asking a model where the paragraph fits best. It would have to read it.
- A place in the text that people can move. Nearly everyone wants these lines at the end, and a letter whose text
  someone edits by hand can have them anywhere.
- Taking the street from the business register. Letters go to a person or a team by email or through a form, and the
  street of the head office looks odd on them.

## What it means

- `letters/around.py` has the four, and `typeset/store.py` puts them on the page. A new way to take a letter out of
  the app has to go through `letter_for`, or it loses them.
- A long paragraph can push a letter to a second page. The fitting tries for one page as before, and the preview
  shows what came out.
