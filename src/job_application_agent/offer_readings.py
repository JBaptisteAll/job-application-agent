"""Measure how well and how steadily the AI reads the offers (issue #32).

The score is computed by Python, so the same facts always give the same score.
The reading of the offer is done by an AI: two readings of one offer gave 82,
then 76. This module compares several readings of one offer with the answers
expected by a human. It calls no AI: `/test-lecture` starts the readings.

Two sets of offers, with the same layout:

- `evaluation/`: fictional offers and a fictional profile, in the repository;
- `user_data/evaluation/`: real offers of the user, never on GitHub, read with
  their own profile.

    <set>/offers/<name>/offer.txt       the text of the offer
    <set>/offers/<name>/expected.toml   the skills that a human reads in it

Three actions:

- `uv run offer-readings prepare public|private` checks the set, removes the
  former readings and lists the files to write;
- `uv run offer-readings check public|private` lists the facts to correct, with
  the checks of `analyse-offer`;
- `uv run offer-readings compare public|private` compares the readings, shows
  the report and keeps it in `user_data/evaluation/results/`.

A skill is **well read** when it is found with the right level. A skill
forgotten, a skill added and a wrong level are mistakes: 8 skills well read and
1 added give 8 out of 9. A name in `tolerated` may be read or not.

A tool to develop the project, not for its users: its messages stay in French.
"""

import argparse
import sys
import tomllib
from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

from job_application_agent.console import use_utf8_output
from job_application_agent.document_checks import names_skill
from job_application_agent.found_skills import mentions
from job_application_agent.offer_analysis import AnalysisError, read_offer, today_here
from job_application_agent.offer_facts import check_offer_facts
from job_application_agent.paths import (
    EVALUATION_RESULTS_FOLDER,
    OFFER_NAME,
    PRIVATE_EVALUATION_FOLDER,
    PROFILE_PATH,
    READINGS_FOLDER,
)
from job_application_agent.profile_reader import normalized
from job_application_agent.scoring import (
    LEVELS,
    GridError,
    load_grid,
    score_offer,
    with_best_choices,
)
from job_application_agent.write_profile import WriteError, read_json

# The fictional offers, in the repository: nothing personal is there.
EVALUATION_FOLDER = Path("evaluation")
READINGS = 3
# The target of #32: 9 skills out of 10 well read, 5 points between two readings.
GOOD_SHARE = 0.9
MAX_SPREAD = 5
EXPECTED_NAME = "expected.toml"
EXPECTED_KEYS = {"tolerated", "skills"}


@dataclass(frozen=True)
class OfferSet:
    """A folder of offers, and the profile they are read with."""

    name: str
    offers: Path
    profile: Path


SETS = {
    "public": OfferSet(
        "public", EVALUATION_FOLDER / "offers", EVALUATION_FOLDER / "profile.json"
    ),
    "private": OfferSet("private", PRIVATE_EVALUATION_FOLDER / "offers", PROFILE_PATH),
}


@dataclass(frozen=True)
class Offer:
    name: str
    text: str
    skills: list[dict[str, Any]]
    tolerated: list[str]


@dataclass
class Comparison:
    """One reading compared with the expected skills."""

    right: int = 0
    # What is wrong, as shown to the user.
    mistakes: list[str] = field(default_factory=list)

    @property
    def total(self) -> int:
        return self.right + len(self.mistakes)


@dataclass
class OfferResult:
    """Every reading of one offer."""

    name: str
    right: int = 0
    total: int = 0
    scores: list[int | None] = field(default_factory=list)
    mistakes: Counter[str] = field(default_factory=Counter)
    unsteady: list[str] = field(default_factory=list)
    # The path of a reading, and why it cannot be used.
    refused: dict[str, list[str]] = field(default_factory=dict)

    @property
    def spread(self) -> int | None:
        """The points between the lowest and the highest scores."""
        numbers = [score for score in self.scores if score is not None]
        return max(numbers) - min(numbers) if numbers else None


# --- The set of offers --------------------------------------------------------


def reading_path(offers: OfferSet, name: str, number: int) -> Path:
    return READINGS_FOLDER / offers.name / name / f"{number}.json"


def load_expected(path: Path, offer: str) -> tuple[list[dict[str, Any]], list[str]]:
    """The answers of a human, checked: a typing mistake would look like a
    mistake of the AI."""
    shown = path.as_posix()
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        raise AnalysisError(f"Fichier introuvable : {shown}") from None
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as error:
        raise AnalysisError(f"{shown} : fichier mal écrit ({error}).") from None
    unknown = sorted(set(data) - EXPECTED_KEYS)
    if unknown:
        raise AnalysisError(f"{shown} : clé inconnue « {unknown[0]} ».")
    skills, tolerated = data.get("skills"), data.get("tolerated", [])
    if not isinstance(skills, list) or not skills:
        raise AnalysisError(f"{shown} : il faut au moins un bloc [[skills]].")
    names = [("tolerated", tolerated)]
    for number, skill in enumerate(skills, start=1):
        place = f"skills[{number}]"
        if not isinstance(skill, dict) or set(skill) != {"names", "level"}:
            raise AnalysisError(f"{shown} : {place} doit avoir « names » et « level ».")
        if skill["level"] not in LEVELS:
            raise AnalysisError(
                f"{shown} : {place}, niveau inconnu « {skill['level']} » "
                f"(attendu : {', '.join(LEVELS)})."
            )
        if not skill["names"]:
            raise AnalysisError(f"{shown} : {place}, il faut au moins un nom.")
        names.append((place, skill["names"]))
    for place, listed in names:
        if not isinstance(listed, list) or not all(
            isinstance(name, str) for name in listed
        ):
            raise AnalysisError(f"{shown} : {place}, liste de noms attendue.")
        for name in listed:
            if not mentions(name, offer):
                raise AnalysisError(
                    f"{shown} : {place}, « {name} » absent de {OFFER_NAME}."
                )
    return skills, tolerated


def load_offers(offers: OfferSet) -> list[Offer]:
    folders = []
    if offers.offers.is_dir():
        folders = sorted(path for path in offers.offers.iterdir() if path.is_dir())
    if not folders:
        raise AnalysisError(
            f"Aucune offre dans {offers.offers.as_posix()}/. Crée un dossier par "
            f"offre, avec {OFFER_NAME} et {EXPECTED_NAME}."
        )
    if not offers.profile.is_file():
        raise AnalysisError(
            f"{offers.profile.as_posix()} introuvable : lance d'abord "
            "« uv run read-profile »."
        )
    found = []
    for folder in folders:
        text = read_offer(folder / OFFER_NAME)
        skills, tolerated = load_expected(folder / EXPECTED_NAME, text)
        found.append(Offer(folder.name, text, skills, tolerated))
    return found


# --- One reading --------------------------------------------------------------


def same_name(first: str, second: str) -> bool:
    """`ML` and `Data Science/ML`: one name holds the other as whole words."""
    return names_skill(first, second) or names_skill(second, first)


def likeness(expected: list[str], read: list[str]) -> tuple[int, int]:
    """How many names are the same, then how many are close."""
    known = {normalized(name) for name in expected}
    same = sum(normalized(name) in known for name in read)
    close = sum(any(same_name(name, other) for other in expected) for name in read)
    return same, close


def compare_skills(offer: Offer, read: list[dict[str, Any]]) -> Comparison:
    """Pair each expected skill with one skill of the reading, the closest first.

    Each one is used once: "Snowflake" and "BigQuery" read as two skills, while
    the offer gives a choice, are one skill well read and one added.
    """
    pairs = sorted(
        (
            (likeness(skill["names"], item["names"]), row, column)
            for row, skill in enumerate(offer.skills)
            for column, item in enumerate(read)
        ),
        key=lambda pair: (-pair[0][0], -pair[0][1], pair[1], pair[2]),
    )
    paired: dict[int, int] = {}
    for (_, close), row, column in pairs:
        if close and row not in paired and column not in paired.values():
            paired[row] = column
    result = Comparison()
    for row, skill in enumerate(offer.skills):
        name = " / ".join(skill["names"])
        if row not in paired:
            result.mistakes.append(f"{name} : oubliée")
            continue
        level = read[paired[row]]["level"]
        if level == skill["level"]:
            result.right += 1
        else:
            result.mistakes.append(
                f"{name} : « {LEVELS[level]} » au lieu de « {LEVELS[skill['level']]} »"
            )
    for column, item in enumerate(read):
        if column in paired.values() or all(
            any(same_name(name, other) for other in offer.tolerated)
            for name in item["names"]
        ):
            continue
        result.mistakes.append(f"{' / '.join(item['names'])} : en trop")
    return result


def other_facts(facts: dict[str, Any]) -> dict[str, str]:
    """The facts besides the skills that change the score, as shown to the user."""
    experience, degree = facts["experience"], facts["degree"]
    years = "aucune" if experience["years"] is None else f"{experience['years']:g}"
    if experience["junior_accepted"]:
        years = "juniors acceptés"
    level = degree["required"] or "aucun"
    if degree["required"] and degree["equivalence"]:
        level += " ou équivalence"
    if degree["required"] and degree["reached"]:
        level += ", atteint"
    languages = sorted(
        f"{normalized(item['name'])} ({'oui' if item['level_reached'] else 'non'})"
        for item in facts["languages"]
    )
    # The experiences are only compared with a number of years.
    counted = "sans effet"
    if experience["years"] and not experience["junior_accepted"]:
        counted = ", ".join(sorted(experience["matching"])) or "aucune"
        if not experience["field"]:
            counted = "toutes"
    return {
        "années demandées": years,
        "expériences qui comptent": counted,
        "atout métier": facts["business"]["level"],
        "langues": ", ".join(languages) or "aucune",
        "diplôme": level,
    }


def links(offer: Offer, facts: dict[str, Any]) -> dict[str, str]:
    """The skill of the profile linked to each skill read, by expected name."""
    found = {}
    for skill in offer.skills:
        for item in facts["skills"]:
            if likeness(skill["names"], item["names"])[1]:
                key = f"lien avec le profil pour {' / '.join(skill['names'])}"
                found.setdefault(key, item["profile_skill"] or "aucun")
    return found


# --- One offer, then the report -----------------------------------------------


def reading_facts(
    path: Path, offer: Offer, profile: dict[str, Any]
) -> tuple[dict[str, Any], list[str]]:
    """The facts of a reading, and why they cannot be used."""
    try:
        facts = read_json(path)
    except (WriteError, UnicodeDecodeError) as error:
        return {}, [str(error)]
    return facts, check_offer_facts(facts, profile, offer.text)


def compare_offer(
    offers: OfferSet, offer: Offer, profile: dict[str, Any], today: date
) -> OfferResult:
    result = OfferResult(offer.name)
    grid = load_grid()
    seen: dict[str, list[str]] = {}
    for number in range(1, READINGS + 1):
        path = reading_path(offers, offer.name, number)
        facts, problems = reading_facts(path, offer, profile)
        if problems:
            result.refused[path.as_posix()] = problems
            continue
        facts = with_best_choices(facts, profile)
        comparison = compare_skills(offer, facts["skills"])
        result.right += comparison.right
        result.total += comparison.total
        result.mistakes.update(comparison.mistakes)
        result.scores.append(score_offer(facts, profile, grid, today).total)
        for name, value in {**other_facts(facts), **links(offer, facts)}.items():
            seen.setdefault(name, []).append(value)
    result.unsteady = [
        f"{name} : {' ; '.join(values)}"
        for name, values in seen.items()
        if len(set(values)) > 1
    ]
    return result


def scores_text(result: OfferResult) -> str:
    numbers = sorted({score for score in result.scores if score is not None})
    if not numbers:
        return "aucune note"
    if len(numbers) == 1:
        return f"{numbers[0]}"
    return f"de {numbers[0]} à {numbers[-1]}"


def is_steady(result: OfferResult) -> bool:
    """Every reading has a score, and they are close to each other."""
    numbers = [score for score in result.scores if score is not None]
    return len(numbers) == READINGS and max(numbers) - min(numbers) <= MAX_SPREAD


def refused_lines(refused: dict[str, list[str]]) -> list[str]:
    lines = ["**Lectures à corriger**", ""]
    for path, why in refused.items():
        lines += [f"- `{path}`", *(f"  - {problem}" for problem in why)]
    return [*lines, ""]


def render_report(offers: OfferSet, results: list[OfferResult], today: date) -> str:
    """The report in Markdown, shown by the skill as it is."""
    right = sum(result.right for result in results)
    total = sum(result.total for result in results)
    refused = {path: why for item in results for path, why in item.refused.items()}
    lines = [f"## Lecture des offres : {offers.name}, {today.isoformat()}", ""]
    lines += [f"Chaque offre est lue {READINGS} fois.", ""]
    lines += ["| Offre | Bien lues | Note | Écart |", "| --- | --- | --- | --- |"]
    for item in results:
        spread = (
            "-"
            if item.spread is None
            else f"{item.spread} point{'s' if item.spread > 1 else ''}"
        )
        lines.append(
            f"| {item.name} | {item.right} sur {item.total} | {scores_text(item)} "
            f"| {spread} |"
        )
    share = right / total if total else 0
    unsteady = [item.name for item in results if not is_steady(item)]
    lines += ["", "**Objectifs**", ""]
    lines.append(
        f"- Au moins 9 compétences sur 10 bien lues : "
        f"{'atteint' if share >= GOOD_SHARE else 'non atteint'} "
        f"({right} sur {total}, soit {share * 10:.1f} sur 10)"
    )
    lines.append(
        f"- Au plus {MAX_SPREAD} points d'écart par offre : "
        + (f"non atteint ({', '.join(unsteady)})" if unsteady else "atteint")
    )
    if refused:
        lines.append(
            f"- Résultat incomplet : {len(refused)} lecture(s) manquante(s) ou refusée(s)"
        )
    lines.append("")
    for item in results:
        if not item.mistakes and not item.unsteady:
            continue
        lines += [f"**{item.name}**", ""]
        read = len(item.scores)
        lines += [
            f"- {mistake} ({count} lecture{'s' if count > 1 else ''} sur {read})"
            for mistake, count in item.mistakes.most_common()
        ]
        lines += [f"- change d'une lecture à l'autre, {text}" for text in item.unsteady]
        lines.append("")
    if refused:
        lines += refused_lines(refused)
    return "\n".join(lines)


def save_report(offers: OfferSet, report: str, today: date) -> Path:
    """Keep every report, to compare the rules before and after a change."""
    name = f"{offers.name}_{today.isoformat()}"
    path, number = EVALUATION_RESULTS_FOLDER / f"{name}.md", 2
    while path.exists():
        path = EVALUATION_RESULTS_FOLDER / f"{name}_{number}.md"
        number += 1
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(report, encoding="utf-8")
    return path


# --- Command ------------------------------------------------------------------


def prepare(offers: OfferSet) -> str:
    """Remove the former readings, then list what to read and where to write."""
    found = load_offers(offers)
    for old in (READINGS_FOLDER / offers.name).glob("*/*.json"):
        old.unlink()
    lines = [f"Profil : {offers.profile.as_posix()}", ""]
    lines += ["| Offre à lire | Fichier à écrire |", "| --- | --- |"]
    for offer in found:
        text = (offers.offers / offer.name / OFFER_NAME).as_posix()
        for number in range(1, READINGS + 1):
            path = reading_path(offers, offer.name, number)
            path.parent.mkdir(parents=True, exist_ok=True)
            lines.append(f"| {text} | {path.as_posix()} |")
    return "\n".join(lines)


def check(offers: OfferSet) -> str:
    """Raise when a reading has facts to correct. No report is written."""
    profile = read_json(offers.profile)
    refused = {}
    for offer in load_offers(offers):
        for number in range(1, READINGS + 1):
            path = reading_path(offers, offer.name, number)
            problems = reading_facts(path, offer, profile)[1]
            if problems:
                refused[path.as_posix()] = problems
    if refused:
        raise AnalysisError("\n".join(refused_lines(refused)).rstrip())
    return "Toutes les lectures sont utilisables."


def compare(offers: OfferSet, today: date) -> str:
    found = load_offers(offers)
    profile = read_json(offers.profile)
    results = [compare_offer(offers, offer, profile, today) for offer in found]
    report = render_report(offers, results, today)
    path = save_report(offers, report, today)
    return f"{report}\nRapport : {path.as_posix()}"


def main(argv: list[str] | None = None) -> int:
    """Run `offer-readings` and return its exit code (0 on success, 1 on error)."""
    use_utf8_output()
    parser = argparse.ArgumentParser(
        prog="offer-readings",
        description="Mesure si les offres sont bien lues, et toujours pareil.",
    )
    parser.add_argument("action", choices=["prepare", "check", "compare"])
    parser.add_argument(
        "set",
        choices=list(SETS),
        help="public : les offres inventées ; private : tes vraies offres",
    )
    args = parser.parse_args(argv)
    offers = SETS[args.set]
    try:
        if args.action == "prepare":
            print(prepare(offers))
        elif args.action == "check":
            print(check(offers))
        else:
            print(compare(offers, today_here()))
    except (AnalysisError, GridError, WriteError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
