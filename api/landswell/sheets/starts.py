"""Texts that employers ask for besides a CV and a letter, and the headings they usually have.

What Finnish universities want in them: https://www.utu.fi has instructions for research plans, and
https://www.uniarts.fi/en/guides/instructions-for-compiling-a-teaching-portfolio/ for portfolios.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from landswell.cv.wording import PaperLanguage


@dataclass(frozen=True)
class Start:
    title: str
    # Empty for a text that's short enough without them.
    headings: Sequence[str] = ()


STARTS: Mapping[PaperLanguage, Sequence[Start]] = {
    "en": (
        Start("Personal statement"),
        Start("Short bio"),
        Start(
            "Research plan",
            (
                "Background",
                "Aims and research questions",
                "Data and methods",
                "Timetable",
                "Expected results",
                "Literature",
            ),
        ),
        Start(
            "Research statement",
            ("What I've studied", "What I'm working on", "What I want to study next"),
        ),
        Start(
            "Teaching portfolio",
            (
                "How I teach",
                "Teaching and supervision",
                "Teaching material",
                "How I've developed as a teacher",
            ),
        ),
        Start("List of publications"),
    ),
    "fi": (
        Start("Lyhyt esittely"),
        Start(
            "Tutkimussuunnitelma",
            (
                "Tausta",
                "Tavoitteet ja tutkimuskysymykset",
                "Aineisto ja menetelmät",
                "Aikataulu",
                "Odotetut tulokset",
                "Kirjallisuus",
            ),
        ),
        Start(
            "Opetusportfolio",
            (
                "Miten opetan",
                "Opetus ja ohjaus",
                "Opetusmateriaalit",
                "Miten olen kehittynyt opettajana",
            ),
        ),
        Start("Julkaisuluettelo"),
    ),
    "sv": (
        Start("Kort presentation"),
        Start(
            "Forskningsplan",
            (
                "Bakgrund",
                "Syfte och forskningsfrågor",
                "Material och metoder",
                "Tidsplan",
                "Förväntade resultat",
                "Litteratur",
            ),
        ),
        Start(
            "Pedagogisk portfolio",
            (
                "Hur jag undervisar",
                "Undervisning och handledning",
                "Läromedel",
                "Hur jag har utvecklats som lärare",
            ),
        ),
        Start("Publikationslista"),
    ),
    "de": (
        Start("Kurzprofil"),
        Start(
            "Forschungsplan",
            (
                "Hintergrund",
                "Ziele und Forschungsfragen",
                "Daten und Methoden",
                "Zeitplan",
                "Erwartete Ergebnisse",
                "Literatur",
            ),
        ),
        Start(
            "Lehrportfolio",
            (
                "Wie ich lehre",
                "Lehre und Betreuung",
                "Lehrmaterial",
                "Wie ich mich als Lehrperson entwickelt habe",
            ),
        ),
        Start("Publikationsliste"),
    ),
}
