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

- **only what the offer asks is scored** (issue #117): a criterion that it does
  not mention leaves the calculation. The points of the others are brought back
  to 100. An offer that cites no skill gets no score;
- several `names` are a choice given by the offer: one of them is enough, and
  the best proven one is taken (`with_best_choices`);
- a skill counts by its best proof: an experience, a project, or the list of
  skills only (`[skills.proof]`);
- what the AI links to the profile must exist in the profile: an unknown
  skill, language or experience never gives points;
- a skill written twice in the offer counts once, at its highest level;
- an offer written in English asks for English, even when it does not say so. The
  tool targets the French market: French is never counted when the profile holds
  it, whatever the interface language;
- the contract and the wishes of the user (target role, ambition) are shown
  beside the score: they do not say how well the profile answers the offer;
- the total is never below 0.

The score is not a chance of being hired: nobody knows the other applicants.

Each component comes with its reason, shown to the user in the interface
language. This language never changes the score (#55): what the offer asks for is
compared with the languages of the profile, never with the one of the messages.
"""

import tomllib
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from job_application_agent.document_checks import all_texts, names_skill
from job_application_agent.found_skills import mentions
from job_application_agent.labels import PRESENT, choice_name
from job_application_agent.language import Text, tr
from job_application_agent.profile_reader import normalized

GRID_PATH = Path(__file__).parent / "scoring_grid.toml"

COMPONENTS = {
    "skills": Text("Compétences", "Skills"),
    "experience": Text("Expérience", "Experience"),
    "business": Text("Atout métier", "Business asset"),
    "language": Text("Langue", "Language"),
    "degree": Text("Diplôme", "Degree"),
}
# Shown beside the score, never counted.
OUTSIDE_SCORE = {
    "contract": Text("Contrat", "Contract"),
    "context": Text("Contexte", "Context"),
}
LEVELS = {
    "required": Text("requise", "required"),
    "recommended": Text("fortement recommandée", "strongly recommended"),
    "plus": Text("un plus", "a plus"),
}
SIGNALS = {
    "target_role": Text("correspond à un poste visé", "matches a target role"),
    "ambition": Text(
        "mène vers l'ambition à long terme", "leads to the long-term ambition"
    ),
    "career_change": Text("ouvert aux reconversions", "open to career changers"),
}
# The languages of an offer, with their names in the profile.
OFFER_LANGUAGE_NAMES = {"fr": ("français", "french"), "en": ("anglais", "english")}
TOTAL_POINTS = 100
# From the best to the weakest.
PROOFS = ("experience", "project", "listed")
# Where a skill is proven. The company, the place and the links prove nothing.
EXPERIENCE_TEXTS = ("job_title_fr", "job_title_en", "full_text", "bullets")
PROJECT_TEXTS = ("name_fr", "name_en", "stack", "full_text", "summary_fr", "summary_en")


class GridError(Exception):
    """A mistake in `scoring_grid.toml`, shown to the user as a message."""


@dataclass(frozen=True)
class Component:
    """The points of one criterion, and why.

    `maximum` is 0 when the offer does not ask for this criterion.
    """

    key: str
    points: int
    maximum: int
    reason: str
    malus: int = 0

    @property
    def label(self) -> str:
        return str(COMPONENTS[self.key])


@dataclass(frozen=True)
class Score:
    """`total` is None when the offer cites no skill to compare."""

    total: int | None
    components: list[Component]
    # The skills that no experience and no project names.
    unproven: list[str]
    # Key of `OUTSIDE_SCORE`, and what to show.
    outside: dict[str, str]


# --- The grid -----------------------------------------------------------------


def load_grid(path: Path = GRID_PATH) -> dict[str, Any]:
    """Read and check the grid, so that a typing mistake is explained."""
    try:
        grid = tomllib.loads(path.read_text(encoding="utf-8-sig"))
    except tomllib.TOMLDecodeError as error:
        raise GridError(
            tr(
                f"{path.name} : fichier mal écrit ({error}).",
                f"{path.name}: badly written file ({error}).",
            )
        ) from None
    needed = {
        "skills": ["points", "weights", "proof"],
        "experience": ["points", "missing"],
        "business": ["points", "partial"],
        "language": ["points"],
        "degree": ["points", "malus"],
    }
    if "version" not in grid:
        raise GridError(
            tr(
                f"{path.name} : il manque « version ».",
                f'{path.name}: "version" is missing.',
            )
        )
    for section, keys in needed.items():
        for key in keys:
            if key not in grid.get(section, {}):
                raise GridError(
                    tr(
                        f"{path.name} : il manque « {key} » dans [{section}].",
                        f'{path.name}: "{key}" is missing in [{section}].',
                    )
                )
    for level in LEVELS:
        if level not in grid["skills"]["weights"]:
            raise GridError(
                tr(
                    f"{path.name} : il manque « {level} » dans [skills.weights].",
                    f'{path.name}: "{level}" is missing in [skills.weights].',
                )
            )
    for proof in PROOFS:
        if proof not in grid["skills"]["proof"]:
            raise GridError(
                tr(
                    f"{path.name} : il manque « {proof} » dans [skills.proof].",
                    f'{path.name}: "{proof}" is missing in [skills.proof].',
                )
            )
    check_numbers(grid, path.name)
    check_missing_years(grid["experience"]["missing"], path.name)
    if not grid["skills"]["points"]:
        raise GridError(
            tr(
                f"{path.name} : les « points » de [skills] doivent dépasser 0.",
                f'{path.name}: the "points" of [skills] must be above 0.',
            )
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
            tr(
                f"{name} : « {place} » doit être un nombre entier positif, lu « {value} ».",
                f'{name}: "{place}" must be a positive whole number, read "{value}".',
            )
        )


def check_missing_years(rows: list[dict[str, int]], name: str) -> None:
    """The rows go up, and only the last one has no `under`."""
    limits = [row.get("under") for row in rows]
    numbers = [limit for limit in limits if limit is not None]
    in_order = numbers == sorted(set(numbers))
    if not rows or limits[-1] is not None or len(numbers) != len(rows) - 1:
        raise GridError(
            tr(
                f"{name} : dans [[experience.missing]], seule la dernière ligne n'a pas "
                "de « under ».",
                f'{name}: in [[experience.missing]], only the last row has no "under".',
            )
        )
    if not in_order or any("points" not in row for row in rows):
        raise GridError(
            tr(
                f"{name} : dans [[experience.missing]], chaque ligne a des « points » et "
                "les « under » vont du plus petit au plus grand.",
                f'{name}: in [[experience.missing]], each row has "points", and the '
                '"under" values go from the smallest to the largest.',
            )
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


def proof_texts(profile: dict[str, Any]) -> dict[str, str]:
    """The texts where a skill can be proven, by kind of proof."""
    return {
        "experience": all_texts(
            [
                entry.get(key)
                for entry in profile["experiences"]
                for key in EXPERIENCE_TEXTS
            ]
        ),
        "project": all_texts(
            [entry.get(key) for entry in profile["projects"] for key in PROJECT_TEXTS]
        ),
    }


def names_to_find(owned: str, offered: list[str], profile: dict[str, Any]) -> set[str]:
    """The names of a skill of the profile, for these names of the offer."""
    names = {
        owned,
        *(name for name in offered if len(offered) == 1 or mentions(name, owned)),
    }
    for item in profile["skills"]:
        both = {item["skill_fr"], item["skill_en"]} - {None}
        if normalized(owned) in map(normalized, both):
            names |= both
    return names


def find_proof(
    owned: str, offered: list[str], profile: dict[str, Any], texts: dict[str, str]
) -> str:
    """The best proof of a skill of the profile, for these names of the offer."""
    names = names_to_find(owned, offered, profile)
    found = [
        place
        for place, text in texts.items()
        if any(names_skill(name, text) for name in names)
    ]
    return min([*found, "listed"], key=PROOFS.index)


def proof_entries(
    owned: str, offered: list[str], profile: dict[str, Any]
) -> dict[str, list[dict[str, Any]]]:
    """The experiences and projects that name a skill, by kind of proof (#101)."""
    names = names_to_find(owned, offered, profile)
    places = {
        "experience": (profile["experiences"], EXPERIENCE_TEXTS),
        "project": (profile["projects"], PROJECT_TEXTS),
    }
    return {
        kind: [
            entry
            for entry in entries
            if any(
                names_skill(name, all_texts([entry.get(key) for key in keys]))
                for name in names
            )
        ]
        for kind, (entries, keys) in places.items()
    }


def shown_skill(item: dict[str, Any]) -> str:
    """The name of a skill of the profile, in the interface language if known."""
    french, english = item["skill_fr"], item["skill_en"]
    return tr(french or english, english or french)


def with_best_choices(facts: dict[str, Any], profile: dict[str, Any]) -> dict[str, Any]:
    """The facts, each choice of the offer linked to the best proven skill.

    For "AWS, GCP or Azure", the AI linked AWS once and Azure twice, and the
    score of one offer moved by 6 points (#32). When the profile has several of
    them, Python takes the best proven, then the first one of the offer.
    """
    known, texts = profile_skills(profile), proof_texts(profile)
    skills = []
    for skill in facts["skills"]:
        owned, offered = skill["profile_skill"], skill["names"]
        if len(offered) > 1 and normalized(owned or "") in known:
            named = [
                shown_skill(item)
                for name in offered
                for item in profile["skills"]
                if mentions(name, item["skill_fr"]) or mentions(name, item["skill_en"])
            ]
            best = min(
                [*named, owned],
                key=lambda name: PROOFS.index(
                    find_proof(name, offered, profile, texts)
                ),
            )
            skill = skill | {"profile_skill": best}
        skills.append(skill)
    return facts | {"skills": skills}


def skill_proofs(
    facts: dict[str, Any], profile: dict[str, Any], grid: dict[str, Any]
) -> dict[str, str]:
    """The best proof of each skill asked that the profile has.

    The key is the name in the profile, as given by the AI. A skill is looked
    for under all its names: the French and the English one, and the one of the
    offer. When the offer gives a choice, only a name found in the one of the
    profile is the same skill: "Azure" for "Microsoft Azure", never "AWS".
    """
    known = profile_skills(profile)
    texts = proof_texts(profile)
    proofs: dict[str, str] = {}
    for skill in asked_skills(facts["skills"], grid["skills"]["weights"]):
        owned = skill["profile_skill"]
        if normalized(owned or "") not in known:
            continue
        # One skill may answer two needs of the offer: its best proof is kept.
        found = find_proof(owned, skill["names"], profile, texts)
        proofs[owned] = min(found, proofs.get(owned, "listed"), key=PROOFS.index)
    return proofs


def score_skills(
    facts: dict[str, Any], profile: dict[str, Any], grid: dict[str, Any]
) -> Component:
    maximum, weights = grid["skills"]["points"], grid["skills"]["weights"]
    asked = asked_skills(facts["skills"], weights)
    missing = missing_skills(facts, profile, grid)
    proofs = skill_proofs(facts, profile, grid)
    possible = sum(weights[skill["level"]] for skill in asked)
    if not possible:
        return Component(
            "skills",
            0,
            0,
            tr("l'offre ne cite aucune compétence", "the offer names no skill"),
        )
    covered = sum(
        weights[skill["level"]]
        * grid["skills"]["proof"][proofs[skill["profile_skill"]]]
        for skill in asked
        if skill not in missing
    )
    reason = tr(
        f"{len(asked) - len(missing)} sur {len(asked)} dans ton profil",
        f"{len(asked) - len(missing)} of {len(asked)} in your profile",
    )
    if missing:
        names = [
            f"{tr(' ou ', ' or ').join(skill['names'])} ({LEVELS[skill['level']]})"
            for skill in missing
        ]
        listed = ", ".join(names)
        reason += tr(f" ; il manque {listed}", f"; missing: {listed}")
    points = rounded(maximum * covered / possible / 100)
    return Component("skills", points, maximum, reason)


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
    """`27` gives `"2 ans et 3 mois"`, or `"2 years and 3 months"`."""
    years, rest = divmod(months, 12)
    many = "s" if years > 1 else ""
    parts = [tr(f"{years} an{many}", f"{years} year{many}")] if years else []
    if rest or not years:
        parts.append(tr(f"{rest} mois", f"{rest} month{'' if rest == 1 else 's'}"))
    return tr(" et ", " and ").join(parts)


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
        return Component(
            "experience",
            0,
            0,
            tr("profils juniors acceptés", "junior profiles accepted"),
        )
    if not asked["years"]:
        return Component(
            "experience", 0, 0, tr("aucune durée demandée", "no duration asked")
        )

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
    wanted, held = duration(asked_months), duration(len(worked))
    if asked["field"]:
        wanted = tr(f"{wanted} en {asked['field']}", f"{wanted} in {asked['field']}")
    reason = tr(
        f"l'offre demande {wanted}, tu as {held}",
        f"the offer asks for {wanted}, you have {held}",
    )
    if undated:
        listed = ", ".join(undated)
        reason += tr(
            f" ; sans dates, non compté : {listed}",
            f"; no dates, not counted: {listed}",
        )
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
    """A sector or a function asked by the offer, and what the profile has."""
    maximum = grid["business"]["points"]
    level, cited = facts["business"]["level"], facts["business"]["experience"]
    experience = next(
        (item for item in profile["experiences"] if item["id"] == cited), None
    )
    if level == "none":
        return Component(
            "business",
            0,
            0,
            tr("aucun secteur ni métier demandé", "no sector or function asked"),
        )
    if level == "missing" or experience is None:
        reason = facts["business"]["reason"] or tr(
            "expérience demandée", "experience asked"
        )
        return Component(
            "business",
            0,
            maximum,
            tr(f"{reason} (absent de ton profil)", f"{reason} (not in your profile)"),
        )
    points = maximum if level == "strong" else grid["business"]["partial"]
    return Component(
        "business",
        points,
        maximum,
        f"{facts['business']['reason']} ({experience['company'] or cited})",
    )


def is_french(name: str | None) -> bool:
    return normalized(name or "") in map(normalized, OFFER_LANGUAGE_NAMES["fr"])


def asked_languages(
    facts: dict[str, Any], profile: dict[str, Any]
) -> list[dict[str, Any]]:
    """The languages to compare with the profile, the same for every interface.

    - The language the offer is written in is asked for, unless the offer already
      gives its own level.
    - French is the exception, on the French market: it is left out when the
      profile holds it at the level asked, and an offer in French is not enough
      to say that it is missing. Many native speakers do not list it.
    """
    held = {normalized(item["language"] or "") for item in profile["languages"]}
    asked = [
        item
        for item in facts["languages"]
        if not (
            is_french(item["name"])
            and item["level_reached"]
            and normalized(item["profile_language"] or "") in held
        )
    ]
    written = facts["language"]
    names = {normalized(name) for name in OFFER_LANGUAGE_NAMES[written]}
    given = any(normalized(item["name"]) in names for item in facts["languages"])
    if written == "fr" or given:
        return asked
    known = [
        item["language"]
        for item in profile["languages"]
        if normalized(item["language"] or "") in names
    ]
    french, english = OFFER_LANGUAGE_NAMES[written]
    name = tr(french, english)
    implied = {
        "name": tr(f"{name} (langue de l'offre)", f"{name} (language of the offer)"),
        "profile_language": known[0] if known else None,
        "level_reached": bool(known),
    }
    return [*asked, implied]


def score_language(
    facts: dict[str, Any], profile: dict[str, Any], grid: dict[str, Any]
) -> Component:
    maximum = grid["language"]["points"]
    asked = asked_languages(facts, profile)
    if not asked:
        reason = tr("aucune autre langue demandée", "no other language asked")
        return Component("language", 0, 0, reason)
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
        listed = ", ".join(missing)
        reason = tr(f"niveau non atteint : {listed}", f"level not reached: {listed}")
        return Component("language", 0, maximum, reason)
    listed = ", ".join(item["name"] for item in asked)
    reason = tr(f"niveau atteint : {listed}", f"level reached: {listed}")
    return Component("language", maximum, maximum, reason)


def context_text(facts: dict[str, Any], profile: dict[str, Any]) -> str:
    """The signals. One that needs an empty field of the profile is ignored."""
    possible = {
        "target_role": bool(profile["search"]["target_roles"]),
        "ambition": bool(profile["search"]["long_term_ambition"]),
        "career_change": True,
    }
    found = [
        str(text)
        for key, text in SIGNALS.items()
        if facts["context"][key] and possible[key]
    ]
    return ", ".join(found) or tr(
        "ne correspond à aucun de tes postes visés", "matches none of your target roles"
    )


def contract_names(contracts: list[str]) -> str:
    """`["CDI", "CDD"]` gives `"CDI ou CDD"`, or `"permanent or fixed-term"`."""
    return tr(" ou ", " or ").join(
        choice_name("contract_types", name) for name in contracts
    )


def contract_text(facts: dict[str, Any], profile: dict[str, Any]) -> str:
    offered, wanted = facts["contracts"], profile["search"]["contract_types"]
    if not offered:
        return tr(
            "non précisé dans l'offre, à vérifier", "not given in the offer, to check"
        )
    names = contract_names(offered)
    if not wanted:
        return tr(
            f"{names} ; ton type de contrat n'est pas renseigné dans profil.md",
            f"{names}; your type of contract is not given in profil.md",
        )
    if {normalized(name) for name in offered} & {normalized(name) for name in wanted}:
        return tr(f"{names}, recherché", f"{names}, wanted")
    return tr(
        f"{names}, alors que tu cherches {contract_names(wanted)}",
        f"{names}, while you are looking for {contract_names(wanted)}",
    )


def score_degree(facts: dict[str, Any], grid: dict[str, Any]) -> Component:
    maximum = grid["degree"]["points"]
    degree = facts["degree"]
    if not degree["required"]:
        return Component(
            "degree", 0, 0, tr("aucun diplôme exigé", "no degree required")
        )
    if degree["reached"]:
        reason = tr(
            f"{degree['required']} exigé, niveau atteint",
            f"{degree['required']} required, level reached",
        )
        return Component("degree", maximum, maximum, reason)
    if degree["equivalence"]:
        reason = tr(
            f"{degree['required']} demandé, équivalence acceptée",
            f"{degree['required']} asked, equivalent accepted",
        )
        return Component("degree", maximum, maximum, reason)
    return Component(
        "degree",
        0,
        maximum,
        tr(
            f"{degree['required']} exigé, sans équivalence",
            f"{degree['required']} required, no equivalent accepted",
        ),
        malus=grid["degree"]["malus"],
    )


# --- The total ----------------------------------------------------------------


def score_offer(
    facts: dict[str, Any], profile: dict[str, Any], grid: dict[str, Any], today: date
) -> Score:
    """The score of an offer, from 0 to 100, on what the offer asks for."""
    components = [
        score_skills(facts, profile, grid),
        score_experience(facts, profile, grid, today),
        score_business(facts, profile, grid),
        score_language(facts, profile, grid),
        score_degree(facts, grid),
    ]
    points = sum(component.points - component.malus for component in components)
    maximum = sum(component.maximum for component in components)
    total = None
    if components[0].maximum:
        total = rounded(TOTAL_POINTS * max(points, 0) / maximum)
    proofs = skill_proofs(facts, profile, grid)
    return Score(
        total,
        components,
        [name for name, proof in proofs.items() if proof == "listed"],
        {
            "contract": contract_text(facts, profile),
            "context": context_text(facts, profile),
        },
    )
