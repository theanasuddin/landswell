"""The part of an ad that says how to apply, sentence by sentence.

What to send often stands in a list: "Please attach the following documents", and under it "A
motivation letter (maximum two pages)". Such a line says nothing about applying by itself.
"""

import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass

from landswell.letters.text import sentences_of
from landswell.reading.blocks import Block

LETTER = (
    r"cover(?:ing)? letters?|motivation(?:al)? letters?|letters? of motivation|"
    r"hakemuskirj\w+|saatekirj\w+|vapaamuotoi\w+ hakemu\w+|motivaatiokirj\w+|personligt brev|"
    r"personliga brev|följebrev|motivationsbrev|(?:motivations|bewerbungs)?anschreiben|"
    r"motivationsschreiben|"
    r"(?:(?:in|and|attach|enclose|include|submit|send us|upload|write us) (?:your|a)|write your) "
    r"(?:(?:short|brief|free-form|one-page|personal) )?letter(?! (?:of|from|by))"
)
_A_LETTER = re.compile(rf"\b(?:{LETTER})\b", re.I)
# A sentence about applying: what to send, attach or upload.
_APPLYING = re.compile(
    r"\b(?:attach|enclos(?:e|ing)|submit(?:ting)?|send(?:ing)?|upload(?:ing)?|"
    r"(?:to|you) apply|apply (?:with|by|now|today|via|through|here|using)|applying|"
    r"include (?:a |an |your |the |links? |copies )|provide (?:a |an |your |us )|"
    r"share (?:a |your )|add (?:an? |your |the )|you (?:can|may|could) (?:also )?(?:add|include)|"
    r"(?:your|the|an?) (?:job )?application|application (?:documents?|materials?|package)|"
    r"required documents|"
    r"liitä\w*|liitt?(?:eeksi|eenä|eet|ää|äen|ämällä)|lähetä\w*|lähettämällä|toimita\w*|jätä|"
    r"hakemu\w+|hakiess\w+|"
    r"bifoga\w*|skicka\w*|ansök\w*|"
    r"beifüg\w*|beizufügen|füge\w*|sende\w*|schick\w*|bewirb|bewerb\w+|hochladen|"
    r"unterlagen|einreich\w*)\b",
    re.I,
)
# What stands over a list of documents, or over a list of what to write about.
_HAND_IN = re.compile(
    r"\b(?:attach\w*|enclos\w+|submit\w*|send\w*|upload\w*|includ\w+|provid\w+|contain\w*|"
    r"consist\w*|documents?|materials|tell us|describe|explain|"
    r"liit\w+|lähet\w+|toimit\w+|sisäl\w+|asiakirj\w+|kerro\w*|kuvaa\w*|"
    r"bifog\w*|bilag\w+|skick\w*|innehåll\w*|handlingar|berätta|beskriv|"
    r"beifüg\w*|beizufügen|send\w+|schick\w*|enthalten|unterlagen|einreich\w*)\b",
    re.I,
)
_A_LIST_OF_THEM = re.compile(
    r"^(?:(?:your |the )?(?:application|required|supporting|requested)? ?"
    r"(?:documents|attachments|enclosures|materials)(?: required| to (?:submit|attach|include))?|"
    r"what to (?:send|submit|attach|include)|(?:hakemuksen |pyydetyt )?liitteet|"
    r"(?:hakemukseen |hakemuksen )?liitettävät asiakirjat|bilagor|(?:bewerbungs)?unterlagen)\W*$",
    re.I,
)
_LEADS_ON = re.compile(r"\b(?:following|seuraav\w+|följande|folgende\w*)\b", re.I)
# A document in a list without bullets is a short line.
_SHORT_LINE = 240


@dataclass(frozen=True)
class Said:
    text: str
    about_applying: bool
    # The line over the list that it's in: "Please attach the following documents:"
    under: str | None = None
    # Whether the sentence before it stands in the same paragraph
    goes_on: bool = False


def sentences_in(blocks: Sequence[Block]) -> Iterator[Said]:
    """Every sentence of an ad, and whether it's about applying."""
    over: str | None = None
    bulleted = False
    for at, block in enumerate(blocks):
        sentences = sentences_of(block.text)
        if bulleted:
            still = block.kind == "item"
        else:
            still = (
                block.kind != "heading"
                and len(block.text) <= _SHORT_LINE
                and not block.text.endswith(":")
            )
        over = over if still else None
        for number, sentence in enumerate(sentences):
            about = over is not None or _APPLYING.search(sentence) is not None
            yield Said(sentence, about, over, goes_on=number > 0)
        if sentences and _stands_over_a_list(block, sentences[-1]):
            over = sentences[-1]
            bulleted = at + 1 < len(blocks) and blocks[at + 1].kind == "item"
            # "The following documents" with no colon says nothing about the next paragraph.
            if not bulleted and not over.endswith(":"):
                over = None


def _stands_over_a_list(block: Block, sentence: str) -> bool:
    if block.kind == "heading" and _A_LIST_OF_THEM.match(sentence):
        return True
    return (
        (sentence.endswith(":") or _LEADS_ON.search(sentence) is not None)
        and _HAND_IN.search(sentence) is not None
        and (_APPLYING.search(sentence) is not None or _A_LETTER.search(sentence) is not None)
    )
