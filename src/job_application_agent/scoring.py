"""Score a job offer against the profile, without AI (issue #29).

The AI only reads the facts of the offer (skills, years, contract, degree...).
This module turns them into points with the grid of `scoring_grid.toml`, so
the same facts always give the same score. The profile is the content of
`user_data/work/profile.json` (`read-profile`, #27).

The facts are a dictionary, checked before by `offer_facts.py`:

    {
      "language": "fr",
      "skills": [
        {"names": ["Snowflake", "BigQuery"], "level": "required",
         "profile_skill": "Snowflake"}
      ],
      "experience": {"years": 3, "junior_accepted": false, "field": "data",
                     "matching": ["exemple-sa-2024-03"]},
      "business": {"level": "strong", "experience": "hotel-exemple-2018-05",
                   "reason": "relation client", "quote": "goût du contact client"},
      "languages": [{"name": "anglais", "profile_language": "Anglais",
                     "level_reached": true, "quote": "anglais courant"}],
      "context": {"target_role": true, "ambition": false, "career_change": false},
      "contracts": ["CDI"],
      "degree": {"required": "Bac+5", "equivalence": true, "reached": false}
    }

Rules applied by the code:

- several `names` are a choice given by the offer: one of them is enough;
- what the AI links to the profile must exist in the profile: an unknown
  skill, language or experience never gives points;
- a skill written twice in the offer counts once, at its highest level;
- a criterion absent from the offer gives 0, except experience and degree,
  where no requirement gives full points, and the contract, which gives half
  of them: most offers that forget it are permanent contracts;
- an offer written in another language than the one of the user asks for this
  language, even when it does not say so;
- the total is never below 0.

Each component comes with its reason, shown to the user. Reasons are in
French for now. English texts are tracked in #55.
"""

import tomllib
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from job_application_agent.profile_reader import normalized
from job_application_agent.profile_writer import PRESENT

GRID_PATH = Path(__file__).parent / "scoring_grid.toml"

COMPONENTS = {
    "skills": "Compétences",
    "experience": "Expérience",
    "business": "Atout métier",
    "language": "Langue",
    "context": "Contexte",
    "contract": "Contrat",
    "degree": "Diplôme",
}
LEVELS = {
    "required": "requise",
    "recommended": "fortement recommandée",
    "plus": "un plus",
}
SIGNALS = {
    "target_role": "correspond à un poste visé",
    "ambition": "mène vers l'ambition à long terme",
    "career_change": "ouvert aux reconversions",
}
# The languages of an offer, with their names in the profile.
OFFER_LANGUAGE_NAMES = {"fr": ("français", "french"), "en": ("anglais", "english")}
TOTAL_POINTS = 100


class GridError(Exception):
    """A mistake in `scoring_grid.toml`, shown to the user as a message."""


@dataclass(frozen=True)
class Component:
    """The points of one criterion, and why."""

    key: str
    points: int
    maximum: int
    reason: str
    malus: int = 0

    @property
    def label(self) -> str:
        return COMPONENTS[self.key]


@dataclass(frozen=True)
class Score:
    total: int
    components: list[Component]


# --- The grid -----------------------------------------------------------------


def load_grid(path: Path = GRID_PATH) -> dict[str, Any]:
    """Read and check the grid, so that a typing mistake is explained."""
    try:
        grid = tomllib.loads(path.read_text(encoding="utf-8-sig"))
    except tomllib.TOMLDecodeError as error:
        raise GridError(f"{path.name} : fichier mal écrit ({error}).") from None
    needed = {
        "skills": ["points", "weights"],
        "experience": ["points", "missing"],
        "business": ["points", "partial"],
        "language": ["points"],
        "context": ["points", "one_signal"],
        "contract": ["points", "unknown"],
        "degree": ["points", "malus"],
    }
    for section, keys in needed.items():
        for key in keys:
            if key not in grid.get(section, {}):
                raise GridError(f"{path.name} : il manque « {key} » dans [{section}].")
    for level in LEVELS:
        if level not in grid["skills"]["weights"]:
            raise GridError(
                f"{path.name} : il manque « {level} » dans [skills.weights]."
            )
    check_numbers(grid, path.name)
    check_missing_years(grid["experience"]["missing"], path.name)
    total = sum(grid[section]["points"] for section in COMPONENTS)
    if total != TOTAL_POINTS:
        raise GridError(
            f"{path.name} : les « points » des 7 composantes font {total}, au lieu "
            f"de {TOTAL_POINTS}."
        )
    return grid


def check_numbers(value: Any, name: str, place: str = "") -> None:
    """Every value of the grid is a whole number, 0 or more."""
    if isinstance(value, dict):
        for key, item in value.items():
            check_numbers(item, name, f"{place}.{key}" if place else key)
    elif isinstance(value, list):
        for item in value:
            check_numbers(item, name, place)
    elif not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise GridError(
            f"{name} : « {place} » doit être un nombre entier positif, lu « {value} »."
        )


def check_missing_years(rows: list[dict[str, int]], name: str) -> None:
    """The rows go up, and only the last one has no `under`."""
    limits = [row.get("under") for row in rows]
    numbers = [limit for limit in limits if limit is not None]
    in_order = numbers == sorted(set(numbers))
    if not rows or limits[-1] is not None or len(numbers) != len(rows) - 1:
        raise GridError(
            f"{name} : dans [[experience.missing]], seule la dernière ligne n'a pas "
            "de « under »."
        )
    if not in_order or any("points" not in row for row in rows):
        raise GridError(
            f"{name} : dans [[experience.missing]], chaque ligne a des « points » et "
            "les « under » vont du plus petit au plus grand."
        )


# --- Skills -------------------------------------------------------------------


def profile_skills(profile: dict[str, Any]) -> set[str]:
    """Every name of the skills of the profile, in French and in English."""
    return {
        normalized(skill[key])
        for skill in profile["skills"]
        for key in ("skill_fr", "skill_en")
        if skill[key]
    }


def asked_skills(
    skills: list[dict[str, Any]], weights: dict[str, int]
) -> list[dict[str, Any]]:
    """The skills of the offer, each one once, at its highest level."""
    ordered = sorted(skills, key=lambda skill: -weights[skill["level"]])
    seen: set[str] = set()
    kept = []
    for skill in ordered:
        names = {normalized(name) for name in skill["names"]}
        if not names & seen:
            kept.append(skill)
        seen |= names
    return kept


def missing_skills(
    facts: dict[str, Any], profile: dict[str, Any], grid: dict[str, Any]
) -> list[dict[str, Any]]:
    """The skills of the offer that the profile does not have."""
    known = profile_skills(profile)
    return [
        skill
        for skill in asked_skills(facts["skills"], grid["skills"]["weights"])
        if normalized(skill["profile_skill"] or "") not in known
    ]


def score_skills(
    facts: dict[str, Any], profile: dict[str, Any], grid: dict[str, Any]
) -> Component:
    maximum, weights = grid["skills"]["points"], grid["skills"]["weights"]
    asked = asked_skills(facts["skills"], weights)
    missing = missing_skills(facts, profile, grid)
    possible = sum(weights[skill["level"]] for skill in asked)
    if not possible:
        return Component("skills", 0, maximum, "l'offre ne cite aucune compétence")
    covered = possible - sum(weights[skill["level"]] for skill in missing)
    reason = f"{len(asked) - len(missing)} sur {len(asked)} dans ton profil"
    if missing:
        names = [
            f"{' ou '.join(skill['names'])} ({LEVELS[skill['level']]})"
            for skill in missing
        ]
        reason += f" ; il manque {', '.join(names)}"
    return Component("skills", rounded(maximum * covered / possible), maximum, reason)


def rounded(value: float) -> int:
    """The nearest whole number, with 0.5 always rounded up."""
    return int(value + 0.5)


# --- Experience ---------------------------------------------------------------


def month_index(text: str | None, last: bool, today: date) -> int | None:
    """`"2024-03"` as a number of months. None when there is no date.

    A year alone starts in January and ends in December. A day is ignored.
    """
    if text is None:
        return None
    if normalized(text) == normalized(PRESENT):
        return today.year * 12 + today.month - 1
    year, _, rest = text.partition("-")
    month = rest.partition("-")[0]
    if not (year.isdecimal() and len(year) == 4):
        return None
    if not month:
        return int(year) * 12 + (11 if last else 0)
    if not month.isdecimal() or not 1 <= int(month) <= 12:
        return None
    return int(year) * 12 + int(month) - 1


def months_of(experience: dict[str, Any], today: date) -> set[int] | None:
    """The months worked, both ends included. None when a date is missing."""
    start = month_index(experience["start"], last=False, today=today)
    end = month_index(experience["end"], last=True, today=today)
    if start is None or end is None:
        return None
    now = today.year * 12 + today.month - 1
    return set(range(start, min(end, now) + 1))


def duration(months: int) -> str:
    """`27` gives `"2 ans et 3 mois"`."""
    years, rest = divmod(months, 12)
    parts = [f"{years} an{'s' if years > 1 else ''}"] if years else []
    if rest or not years:
        parts.append(f"{rest} mois")
    return " et ".join(parts)


def score_experience(
    facts: dict[str, Any], profile: dict[str, Any], grid: dict[str, Any], today: date
) -> Component:
    """Compare the years asked with the dates of `experiences.md`.

    When the offer names a field, only the matching experiences count.
    Otherwise, they all do. A month worked in two positions counts once.
    """
    maximum = grid["experience"]["points"]
    asked = facts["experience"]
    if asked["junior_accepted"]:
        return Component("experience", maximum, maximum, "profils juniors acceptés")
    if not asked["years"]:
        return Component("experience", maximum, maximum, "aucune durée demandée")

    worked: set[int] = set()
    undated = []
    for experience in profile["experiences"]:
        if asked["field"] and experience["id"] not in asked["matching"]:
            continue
        months = months_of(experience, today)
        if months is None:
            undated.append(experience["id"])
        else:
            worked |= months

    asked_months = rounded(asked["years"] * 12)
    missing = asked_months - len(worked)
    field = f" en {asked['field']}" if asked["field"] else ""
    reason = (
        f"l'offre demande {duration(asked_months)}{field}, "
        f"tu as {duration(len(worked))}"
    )
    if undated:
        reason += f" ; sans dates, non compté : {', '.join(undated)}"
    if missing <= 0:
        return Component("experience", maximum, maximum, reason)
    row = next(
        row
        for row in grid["experience"]["missing"]
        if "under" not in row or missing < row["under"] * 12
    )
    return Component(
        "experience", row["points"], maximum, reason, malus=row.get("malus", 0)
    )


# --- The other components -----------------------------------------------------


def score_business(
    facts: dict[str, Any], profile: dict[str, Any], grid: dict[str, Any]
) -> Component:
    maximum = grid["business"]["points"]
    level, cited = facts["business"]["level"], facts["business"]["experience"]
    experience = next(
        (item for item in profile["experiences"] if item["id"] == cited), None
    )
    if level == "none" or experience is None:
        return Component("business", 0, maximum, "aucune expérience métier utile ici")
    points = maximum if level == "strong" else grid["business"]["partial"]
    return Component(
        "business",
        points,
        maximum,
        f"{facts['business']['reason']} ({experience['company'] or cited})",
    )


def implied_language(
    facts: dict[str, Any], profile: dict[str, Any]
) -> list[dict[str, Any]]:
    """The language the offer is written in, when the user speaks another one.

    Nothing is added when the offer already asks for it with its own level.
    """
    front_matter = profile.get("front_matter", {}).get("profil", {})
    if facts["language"] == (front_matter.get("interface_language") or "fr"):
        return []
    names = {normalized(name) for name in OFFER_LANGUAGE_NAMES[facts["language"]]}
    if any(normalized(item["name"]) in names for item in facts["languages"]):
        return []
    known = [
        item["language"]
        for item in profile["languages"]
        if normalized(item["language"] or "") in names
    ]
    name = OFFER_LANGUAGE_NAMES[facts["language"]][0]
    return [
        {
            "name": f"{name} (langue de l'offre)",
            "profile_language": known[0] if known else None,
            "level_reached": bool(known),
        }
    ]


def score_language(
    facts: dict[str, Any], profile: dict[str, Any], grid: dict[str, Any]
) -> Component:
    maximum = grid["language"]["points"]
    asked = [*facts["languages"], *implied_language(facts, profile)]
    if not asked:
        return Component("language", 0, maximum, "aucune autre langue demandée")
    known = {
        normalized(item["language"])
        for item in profile["languages"]
        if item["language"]
    }
    missing = [
        item["name"]
        for item in asked
        if not item["level_reached"]
        or normalized(item["profile_language"] or "") not in known
    ]
    if missing:
        reason = f"niveau non atteint : {', '.join(missing)}"
        return Component("language", 0, maximum, reason)
    names = ", ".join(item["name"] for item in asked)
    return Component("language", maximum, maximum, f"niveau atteint : {names}")


def score_context(
    facts: dict[str, Any], profile: dict[str, Any], grid: dict[str, Any]
) -> Component:
    """Count the signals. One that needs an empty field of the profile is ignored."""
    maximum = grid["context"]["points"]
    possible = {
        "target_role": bool(profile["search"]["target_roles"]),
        "ambition": bool(profile["search"]["long_term_ambition"]),
        "career_change": True,
    }
    found = [
        text for key, text in SIGNALS.items() if facts["context"][key] and possible[key]
    ]
    if not found:
        return Component("context", 0, maximum, "aucun signal favorable")
    points = maximum if len(found) > 1 else grid["context"]["one_signal"]
    return Component("context", points, maximum, ", ".join(found))


def score_contract(
    facts: dict[str, Any], profile: dict[str, Any], grid: dict[str, Any]
) -> Component:
    maximum = grid["contract"]["points"]
    offered, wanted = facts["contracts"], profile["search"]["contract_types"]
    if not offered:
        reason = "contrat non précisé dans l'offre, à vérifier"
        return Component("contract", grid["contract"]["unknown"], maximum, reason)
    if not wanted:
        reason = "type de contrat non renseigné dans profil.md"
        return Component("contract", 0, maximum, reason)
    names = " ou ".join(offered)
    if {normalized(name) for name in offered} & {normalized(name) for name in wanted}:
        return Component("contract", maximum, maximum, f"{names}, recherché")
    reason = f"{names}, alors que tu cherches {' ou '.join(wanted)}"
    return Component("contract", 0, maximum, reason)


def score_degree(facts: dict[str, Any], grid: dict[str, Any]) -> Component:
    maximum = grid["degree"]["points"]
    degree = facts["degree"]
    if not degree["required"]:
        return Component("degree", maximum, maximum, "aucun diplôme exigé")
    if degree["reached"]:
        reason = f"{degree['required']} exigé, niveau atteint"
        return Component("degree", maximum, maximum, reason)
    if degree["equivalence"]:
        reason = f"{degree['required']} demandé, équivalence acceptée"
        return Component("degree", maximum, maximum, reason)
    return Component(
        "degree",
        0,
        maximum,
        f"{degree['required']} exigé, sans équivalence",
        malus=grid["degree"]["malus"],
    )


# --- The total ----------------------------------------------------------------


def score_offer(
    facts: dict[str, Any], profile: dict[str, Any], grid: dict[str, Any], today: date
) -> Score:
    """The score of an offer, between 0 and 100, with its 7 components."""
    components = [
        score_skills(facts, profile, grid),
        score_experience(facts, profile, grid, today),
        score_business(facts, profile, grid),
        score_language(facts, profile, grid),
        score_context(facts, profile, grid),
        score_contract(facts, profile, grid),
        score_degree(facts, grid),
    ]
    total = sum(component.points - component.malus for component in components)
    return Score(max(total, 0), components)
