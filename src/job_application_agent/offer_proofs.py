"""Compare the years and the degree of an offer with their quotes (issue #99).

A quote proved only that a sentence exists: "3 à 5 ans" was accepted for one
year, and a degree forgotten by the AI was never seen. This module reads the
numbers that can be read without AI:

- **years**: "3 à 5 ans", "3+ years", "trois ans". For a range, the lower bound
  counts, as in the skill;
- **degrees**: "Bac+5", "Bac +3/5";
- **the salary**: an amount in the same line as a word such as "salaire" (#101).

A number that its own quote contradicts is a problem for the AI to fix. A
number found in the offer while the AI kept nothing is an alert for the user:
"Bac+5 apprécié" is not mandatory, so the AI may be right.

Known limits: a duration in months or a maximum ("moins de 3 ans") is not
compared, and a degree written in words ("Master", "école d'ingénieurs") is not
read.
"""

import re
import unicodedata
from typing import Any

from job_application_agent.language import tr

_WORDS = {
    "un": 1,
    "une": 1,
    "deux": 2,
    "trois": 3,
    "quatre": 4,
    "cinq": 5,
    "six": 6,
    "sept": 7,
    "huit": 8,
    "neuf": 9,
    "dix": 10,
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
}
_NUMBER = rf"(?:\d{{1,2}}|{'|'.join(_WORDS)})"
_UNIT = r"(?:ans?|années?|years?|yrs?)"
_SPACE = r"[^\S\n]*"
# "3 ans", "3+ years", "3 à 5 ans", "3 ans à 5 ans", "trois (3) ans".
_ASKED_YEARS = re.compile(
    rf"(?<![\w+,.])(?P<low>{_NUMBER})\)?{_SPACE}\+?{_SPACE}"
    rf"(?:{_UNIT}?{_SPACE}(?:à|a|to|ou|or|et|and|[-–—/]){_SPACE}"
    rf"(?P<high>{_NUMBER})\)?{_SPACE}\+?{_SPACE})?{_UNIT}\b",
    re.IGNORECASE,
)
# Up to four words between the years and "expérience", without any comma or full
# stop: "Depuis 10 ans, nous offrons une expérience unique" asks for nothing.
_GAP = r"(?:[^\S\n]|['’:(-])+"
_EXPERIENCE_AFTER = re.compile(
    rf"{_GAP}(?:\w+{_GAP}){{0,4}}exp[ée]riences?\b", re.IGNORECASE
)
_EXPERIENCE_BEFORE = re.compile(
    rf"\bexp[ée]riences?{_GAP}(?:\w+{_GAP}){{0,4}}$", re.IGNORECASE
)
_NOT_COMPARED = re.compile(
    r"\b(?:mois|months?|moins de|jusqu|maximum|less than|up to|under)", re.IGNORECASE
)
_DEGREE = re.compile(
    r"\bbac\s*\+\s*(\d)(?:\s*(?:/|-|à|a|ou|or)\s*(?:bac\s*)?\+?\s*(\d)\b(?!\s*an))?",
    re.IGNORECASE,
)

_AMOUNT = re.compile(
    r"(?:[€$£]\s?\d[\d\s.,]*k?\b|\d[\d\s.,]*(?:k\s?)?(?:€|\$|£|euros?\b|eur\b))",
    re.IGNORECASE,
)
_SALARY = re.compile(
    r"\b(?:salaires?|r[ée]mun[ée]rations?|salary|compensation|package|bruts?)\b",
    re.IGNORECASE,
)


def _composed(text: str) -> str:
    """Each accented letter as one character, as the patterns expect."""
    return unicodedata.normalize("NFC", text)


def _value(number: str) -> int:
    return int(number) if number.isdigit() else _WORDS[number.lower()]


def asked_years(text: str) -> list[int]:
    """The years asked: `"3 à 5 ans"` gives `[3]`, `"CDI"` gives `[]`."""
    return [
        min(_value(number) for number in (match["low"], match["high"]) if number)
        for match in _ASKED_YEARS.finditer(_composed(text))
    ]


def bac_levels(text: str) -> set[str]:
    """`"Bac+3/5"` gives `{"3", "5"}`."""
    return {
        level for match in _DEGREE.finditer(text) for level in match.groups() if level
    }


def years_problem(years: float | None, quote: str | None) -> str | None:
    """Why the quote does not prove this number of years, or None."""
    if years is None or not quote or _NOT_COMPARED.search(quote):
        return None
    asked = asked_years(quote)
    if not asked:
        # "3 belles années" is not understood, but its number is there.
        if f"{years:g}" in re.findall(r"\d+", quote):
            return None
        # "Une expérience préalable" was read as 1 year, then as nothing: the
        # same offer got two scores (#117). Without a number, nothing is counted.
        return tr(
            f"la citation ne donne aucun nombre d'années, écris null : « {quote} »",
            f'the quote gives no number of years, write null: "{quote}"',
        )
    if years in asked:
        return None
    shown = tr(" ou ", " or ").join(map(str, asked))
    return tr(
        f"la citation demande {shown} an(s), pas {years:g} : « {quote} » "
        "(pour une fourchette, garde le plus petit nombre)",
        f'the quote asks for {shown} year(s), not {years:g}: "{quote}" '
        "(for a range, keep the lowest number)",
    )


def degree_problem(required: str | None, quote: str | None) -> str | None:
    """Why the quote does not prove this level, or None."""
    if not required or not quote:
        return None
    kept, asked = bac_levels(required), bac_levels(quote)
    if not kept or not asked or kept <= asked:
        return None
    shown = tr(" ou ", " or ").join(f"Bac+{level}" for level in sorted(asked))
    return tr(
        f"la citation demande {shown}, pas {required} : « {quote} »",
        f'the quote asks for {shown}, not {required}: "{quote}"',
    )


def salary_problem(quote: str | None) -> str | None:
    """Why the quote gives no salary, or None: « Rémunération attractive »."""
    if not quote or re.search(r"\d", quote):
        return None
    return tr(
        f"la citation ne donne aucun montant, écris null : « {quote} »",
        f'the quote gives no amount, write null: "{quote}"',
    )


def salary_given(offer: str) -> str | None:
    """The first line of the offer that gives a salary with its amount."""
    for line in _composed(offer).splitlines():
        amount = _AMOUNT.search(line)
        if amount and _SALARY.search(line):
            # A page can hold the whole offer in one line: a few words are enough.
            start = line.rfind(" ", 0, max(amount.start() - 40, 0)) + 1
            return " ".join(line[start : amount.end()].split())
    return None


def experience_asked(offer: str) -> str | None:
    """The first years of experience named in the offer, as they are written."""
    text = _composed(offer)
    for match in _ASKED_YEARS.finditer(text):
        after = _EXPERIENCE_AFTER.match(text, match.end())
        # A few words are enough: the whole text would be read each time.
        before = _EXPERIENCE_BEFORE.search(text[: match.start()][-120:])
        if after or before:
            passage = before[0] if before else ""
            passage += match[0] + (after[0] if after else "")
            return " ".join(passage.split())
    return None


def forgotten(facts: dict[str, Any], offer: str) -> list[str]:
    """What the offer gives and the facts do not keep, for the user to check."""
    found = []
    experience = facts["experience"]
    if experience["years"] is None and not experience["junior_accepted"]:
        passage = experience_asked(offer)
        if passage:
            found.append(
                tr(
                    f"l'offre dit « {passage} », mais l'analyse ne "
                    "compte aucune année demandée : à vérifier",
                    f'the offer says "{passage}", but the analysis counts no year '
                    "asked: to check",
                )
            )
    if facts["degree"]["required"] is None:
        match = _DEGREE.search(offer)
        if match:
            passage = " ".join(match[0].split())
            found.append(
                tr(
                    f"l'offre dit « {passage} », mais l'analyse le compte comme non "
                    "obligatoire : à vérifier",
                    f'the offer says "{passage}", but the analysis counts it as not '
                    "mandatory: to check",
                )
            )
    if facts["quotes"]["salary"] is None:
        passage = salary_given(offer)
        if passage:
            found.append(
                tr(
                    f"l'offre dit « {passage} », mais l'analyse ne garde aucun salaire : "
                    "à vérifier",
                    f'the offer says "{passage}", but the analysis keeps no salary: '
                    "to check",
                )
            )
    return found
