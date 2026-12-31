"""Check the texts the AI writes for an application, without any AI call (#28).

The CV and the cover letter of an offer hold a few texts written by the AI:
the profile paragraph, the project syntheses, the adjusted bullet points and
the body of the letter. Each one has a **source**: the texts of the profile
that it is allowed to use. This module looks for what the source does not
hold:

- a **number** that the source does not give;
- a **skill** that the source does not name: another skill of the profile, or
  a skill asked by the offer that the user does not have. This is how a skill
  the user lacks never reaches a document;
- a **detail** that the user marked `Exclusions` (#106), wherever it is;
- a **sign** that no written text may hold: em dash, double space, bold or
  italic marks, placeholder.

Unlike the number alerts of `check-texts` (#25), these are problems to fix:
nobody reviewed these texts yet, and the AI can always remove a fact.

A tool that is neither in the profile nor in the offer cannot be recognised as
a tool without a list that would never be complete. `unknown_names` lists the
words with a capital letter that the profile does not hold instead (#106).
They are **shown to the user**, never refused: a name can be right and absent
from the profile. Known limit: "pandas", or "Kafka" as the first word of a
sentence, is not listed. The second reading (#28) covers this case.
"""

import re
from typing import Any

from job_application_agent.fact_checks import invented_numbers, normalize_number
from job_application_agent.found_skills import mentions
from job_application_agent.language import Text, tr
from job_application_agent.profile_reader import normalized

FORBIDDEN_SIGNS = [
    (re.compile("—"), Text("tiret long « — »", 'em dash "—"')),
    (re.compile(r"  +"), Text("espaces en double", "double spaces")),
    (
        re.compile(r"\*\*|__|(?<!\w)\*(?=\w)"),
        Text("marques de gras ou d'italique", "bold or italic marks"),
    ),
    (re.compile(r"\[[^\]]*\]"), Text("repère entre crochets", "mark in brackets")),
    (re.compile(r"[\r\n]"), Text("retour à la ligne", "line break")),
]
# "6 ans d'expérience" is often the sum of several positions: no source holds
# this number, so the user checks it instead of the AI removing it.
_DURATION = re.compile(r"(\d+(?:[.,]\d+)?)\s*(?:ans|années|years)\b", re.IGNORECASE)
# A word starts with a letter and may hold the signs of a tool: `C#`, `Node.js`.
_WORD = re.compile(r"(?<!\w)[^\W\d_](?:[\w+#]|\.(?=\w))*")
_SENTENCE_START = re.compile(r"(?<=[.!?:])\s+")
# English writes these words with a capital letter: they are not names.
_NOT_NAMES = {
    "i",
    "january",
    "february",
    "march",
    "april",
    "may",
    "june",
    "july",
    "august",
    "september",
    "october",
    "november",
    "december",
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
}


def all_texts(data: Any) -> str:
    """Every text of a part of `profile.json`, one per line: a source."""
    if isinstance(data, str):
        return data
    if isinstance(data, dict):
        data = data.values()
    elif not isinstance(data, list | tuple):
        return ""
    return "\n".join(text for text in map(all_texts, data) if text)


def same_name(name: str) -> str:
    """A name ready to be compared: "APIs" and "API" are one skill (issue #136).

    A final `s` only counts as a plural after three letters: `SAS` and `JS` are
    names of their own.
    """
    return re.sub(r"(?<=\w{3})s\b", "", normalized(name))


def skill_names(profile: dict[str, Any], facts: dict[str, Any]) -> dict[str, list[str]]:
    """The skills to look for in a text, with every name each one is known by.

    The key is the name shown in a problem. A skill of the profile has its
    French and English names, plus the one used by the offer; a skill that
    the user does not have only has the names of the offer.
    """
    groups: dict[str, list[str]] = {}
    # For each name, ready to be compared, the group that holds it.
    keys: dict[str, str] = {}
    for skill in profile["skills"]:
        both = (skill["skill_fr"], skill["skill_en"])
        names = list(dict.fromkeys(name for name in both if name))
        if names:
            groups[names[0]] = names
            keys.update({same_name(name): names[0] for name in names})
    for skill in facts["skills"]:
        owner = keys.get(same_name(skill["profile_skill"] or ""))
        for name in skill["names"]:
            # A name already known, or its other form: "APIs" for "API".
            group = keys.get(same_name(name))
            # "Snowflake ou BigQuery", covered by Snowflake: BigQuery is still
            # a skill that the user does not have. Only a choice of one name
            # is another way to write the skill of the profile.
            if group is None and len(skill["names"]) == 1:
                group = owner
            group = group or name
            names = groups.setdefault(group, [])
            if normalized(name) not in map(normalized, names):
                names.append(name)
            keys[same_name(name)] = group
    return groups


def names_skill(name: str, text: str) -> bool:
    """`text` names this skill, accents and case ignored.

    A name of one or two letters is also a common word or a part of one:
    `R`, `C` and `Go` must have their capital letters, and `R&D` is not `R`.
    """
    if len(name) <= 2:
        pattern = rf"(?<![\w&]){re.escape(name)}(?![\w&+#])"
        return re.search(pattern, text) is not None
    return mentions(normalized(name), normalized(text))


def unknown_skills(text: str, source: str, names: dict[str, list[str]]) -> list[str]:
    """The skills named in `text` that `source` names under none of their names."""
    return [
        shown
        for shown, group in names.items()
        if any(names_skill(name, text) for name in group)
        and not any(names_skill(name, source) for name in group)
    ]


def _looks_like_a_name(word: str, first: bool) -> bool:
    """`Kafka`, `PySpark` or `n8n`. The first word of a sentence always has a
    capital letter, so it needs another one, or a digit."""
    if not first and word[0].isupper():
        return True
    return any(char.isupper() or char.isdigit() for char in word[1:])


def unknown_names(text: str, source: str) -> list[str]:
    """The words of `text` with a capital letter that `source` does not hold.

    Words that follow each other are one name: "Monte Carlo". A final `s` does
    not count, so "Engineers" is found in "Analytics Engineer".
    """

    def key(word: str) -> str:
        return normalized(word).removesuffix("s")

    known = {key(word) for word in _WORD.findall(source)}
    found: list[str] = []
    for sentence in _SENTENCE_START.split(text):
        end = None
        for number, match in enumerate(_WORD.finditer(sentence)):
            word = match[0]
            if (
                not _looks_like_a_name(word, first=number == 0)
                or normalized(word) in _NOT_NAMES
                or key(word) in known
            ):
                continue
            if end is not None and sentence[end : match.start()] == " ":
                found[-1] += f" {word}"
            else:
                found.append(word)
            end = match.end()
    return list(dict.fromkeys(found))


def linked_names(facts: dict[str, Any]) -> list[str]:
    """The names of the offer that the analysis links to a skill of the profile.

    "CI/CD", covered by GitHub Actions: the user already checked this link with
    the analysis, so the name is not a question (issue #123). In a choice of
    several names, nothing tells which one the user knows: none is listed.
    """
    return [
        skill["names"][0]
        for skill in facts["skills"]
        if skill["profile_skill"] and len(skill["names"]) == 1
    ]


def names_to_check(where: str, text: str, source: str) -> list[str]:
    """The notes shown to the user, one per name absent from their profile."""
    return [
        tr(
            f"« {name} », dans {where}, n'est pas dans ton profil : est-ce vrai ?",
            f'"{name}", in {where}, is not in your profile: is it true?',
        )
        for name in unknown_names(text, source)
    ]


def details_not_to_cite(text: str, profile: dict[str, Any]) -> list[str]:
    """The details marked `Exclusions` that `text` holds.

    They count in the whole document: a detail of one experience must not come
    back in the profile paragraph. Accents and case are ignored.
    """
    compared = normalized(text)
    marked = [
        detail
        for section in ("experiences", "projects")
        for entry in profile[section]
        # Missing from a `profile.json` written before #106.
        for detail in entry.get("do_not_cite", [])
    ]
    return [
        detail
        for detail in dict.fromkeys(marked)
        if mentions(normalized(detail), compared)
    ]


def check_signs(text: str) -> list[str]:
    """The forbidden signs of a written text."""
    return [
        tr(f"{label} interdit(s)", f"{label} not allowed")
        for pattern, label in FORBIDDEN_SIGNS
        if pattern.search(text)
    ]


def without_durations(text: str) -> str:
    """`"6 ans et 40 tests"` gives `"  et 40 tests"`."""
    return _DURATION.sub(" ", text)


def durations_to_check(text: str, source: str) -> list[str]:
    """The durations in years that the source does not give, such as `"6 ans"`.

    A duration is compared with durations only: "6 tableaux" does not prove it.
    """
    known = {normalize_number(match[1]) for match in _DURATION.finditer(source)}
    return [
        match[0]
        for match in _DURATION.finditer(text)
        if normalize_number(match[1]) not in known
    ]


def trap_words(analysis: dict[str, Any]) -> list[str]:
    """The words that a message hidden in the offer asks an AI to write (#29)."""
    message = analysis["message_to_ai"]
    return message["trap_words"] if message else []


def trap_words_in(text: str, analysis: dict[str, Any]) -> list[str]:
    """The trap words found in `text`. A recruiter's filter would discard it."""
    compared = normalized(text)
    return [
        word for word in trap_words(analysis) if mentions(normalized(word), compared)
    ]


def check_written(
    text: str,
    source: str,
    names: dict[str, list[str]],
    allow_durations: bool = False,
) -> list[str]:
    """What the AI must fix in a written text.

    With `allow_durations`, a number of years is left to the user, who gets
    it through `durations_to_check`.
    """
    problems = check_signs(text)
    checked = without_durations(text) if allow_durations else text
    problems += [
        tr(
            f"le nombre {number} n'est pas dans la source",
            f"the number {number} is not in the source",
        )
        for number in invented_numbers(checked, source)
    ]
    problems += [
        tr(f"« {name} » n'est pas dans la source", f'"{name}" is not in the source')
        for name in unknown_skills(text, source, names)
    ]
    return problems
