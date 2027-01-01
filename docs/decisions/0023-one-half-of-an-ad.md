# 23. An ad that says everything twice is read once, and a letter answers what the ad asks

Date: 2027-01-01. Status: accepted.

## Context

Finnish universities and cities write an ad in Finnish and then say the same in English. Read as one text, it's
an ad in Finnish: it "probably needs Finnish", it lists every requirement twice, and the score of a person who
doesn't speak the language falls by twelve points. All of that is wrong, because half of the ad was written for
them.

Those ads are also the ones that say what a letter should be about: "a motivation letter (maximum two pages)
describing your research experience and a problem you've solved. Please also explain what you would bring."
Landswell wrote a good general letter, which didn't answer that. It didn't even see that a letter was asked
for, because the sentence stood in a list under "Please attach the following documents".

## Decision

One version of an ad counts: the English one where there is one, and otherwise the first. Rules tell the
language of each line from its small words, put the lines together into stretches, and compare the stretches.
Two of them are the same ad when they're about as long and have about as many points. "About us" in English
above an ad in German is no second version. The page still shows the whole ad, with a line that says which part
Landswell goes by.

A list belongs to the line above it. So a point under "Please attach" names a document, and a point under "In
your letter, tell us" is something to write about.

What the ad wants to read goes to the model that writes the letter, in the ad's own words, and decides what the
rules choose from the profile. The person sees the same sentences above the form and beside the finished letter.
When an ad asks for a lot, or allows two pages, the letter may fill a page: 250 to 350 words in five
paragraphs. The person can change that. Told to write 300 to 400 words, the real models went through the CV fact
by fact. So a page tells of two or three pieces of work and leaves the rest to the CV, and the form asks for
something that only the person can know.

Two kinds of wishes stay with the person:

- What they'd like to earn and when they could start. No model hears the question. Landswell reminds them before
  they send.
- "Please don't use AI to write your application." Landswell shows the sentence and says to write this one
  yourself.

## What we looked at

1,405 real ads. One says everything twice, in English and German. Seven more are in a language that Landswell
took for English, and eight have an English frame around a German ad. Five say what a letter should be about,
five ask for the pay, five for the first day, and one wants no machine at all. Such ads are rare on the career
sites that we read by ourselves. They come in through links that people add, and it's worth it for those.

## Options we turned down

- Asking a model which half to read. Rules do it in a few milliseconds, give the same answer each time, and work
  for every ad when no model has time.
- Keeping both halves and dropping what's there twice. The lines don't match word for word, and a requirement
  that only one half has is usually a slip.
- A letter of two pages because two are allowed. Nobody reads the second one more closely than the first.
- Hiding the button for a draft when an ad wants no text from a machine. People can judge that themselves, once
  they know.

## Consequences

Somebody who reads Finnish better than English now gets the must-haves in English for such an ad. Everything
that Landswell writes is in English as well, so for now that's the same choice.

The length of a letter is stored as one of three words instead of a yes or no.
