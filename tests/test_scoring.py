"""Tests for the score of a job offer (issue #29). Every value is fictional."""

import copy
from datetime import date

import pytest

from job_application_agent.scoring import (
    GRID_PATH,
    GridError,
    duration,
    load_grid,
    score_offer,
)

TODAY = date(2026, 12, 15)
GRID = load_grid()


def experience(identifier: str, start: str | None, end: str | None) -> dict:
    return {"id": identifier, "company": "Exemple SA", "start": start, "end": end}


PROFILE = {
    "search": {
        "target_roles": ["Data Analyst"],
        "contract_types": ["CDI", "CDD"],
        "long_term_ambition": "Data Engineer",
    },
    "skills": [
        {"skill_fr": "SQL", "skill_en": "SQL"},
        {"skill_fr": "Modélisation des données", "skill_en": "Data Modeling"},
        {"skill_fr": "Snowflake", "skill_en": None},
    ],
    "languages": [{"language": "Anglais"}],
    "experiences": [
        # 21 months of data, then 60 months in a hotel.
        experience("data-2025-04", "2025-04", "présent"),
        experience("hotel-2018-01", "2018-01", "2022-12"),
    ],
}

# An offer that fits the profile on every criterion.
FACTS = {
    "language": "fr",
    "skills": [{"names": ["SQL"], "level": "required", "profile_skill": "SQL"}],
    "experience": {
        "years": 1,
        "junior_accepted": False,
        "field": "data",
        "matching": ["data-2025-04"],
    },
    "business": {
        "level": "strong",
        "experience": "hotel-2018-01",
        "reason": "relation client",
    },
    "languages": [
        {"name": "anglais", "profile_language": "Anglais", "level_reached": True}
    ],
    "context": {"target_role": True, "ambition": True, "career_change": False},
    "contracts": ["CDI"],
    "degree": {"required": None, "equivalence": False, "reached": False},
}


def score(profile: dict | None = None, **changes):
    """The score of `FACTS`, with some facts replaced."""
    facts = copy.deepcopy(FACTS) | changes
    return score_offer(facts, profile or PROFILE, GRID, TODAY)


def part(key: str, profile: dict | None = None, **changes):
    """One component of the score."""
    components = score(profile, **changes).components
    return next(item for item in components if item.key == key)


def skill(names: str, level: str, profile_skill: str | None = None) -> dict:
    return {
        "names": names.split("/"),
        "level": level,
        "profile_skill": profile_skill,
    }


def asked(years: float | None, **changes) -> dict:
    return FACTS["experience"] | {"years": years} | changes


def with_experiences(*experiences: dict) -> dict:
    return PROFILE | {"experiences": list(experiences)}


# --- The total ----------------------------------------------------------------


def test_an_offer_that_fits_on_everything_gets_100():
    result = score()
    assert result.total == 100
    assert [item.points for item in result.components] == [40, 20, 10, 5, 5, 10, 10]
    assert all(item.points == item.maximum for item in result.components)
    assert all(item.label and item.reason for item in result.components)


def test_an_empty_offer_only_gets_experience_and_degree():
    result = score(
        skills=[],
        experience=asked(None, field=None, matching=[]),
        business={"level": "none", "experience": None},
        languages=[],
        context={"target_role": False, "ambition": False, "career_change": False},
        contracts=[],
    )
    # Experience 20, contract 5 and degree 10.
    assert result.total == 35


def test_the_total_is_never_below_zero():
    result = score(
        skills=[skill("Scala", "required")],
        experience=asked(12),
        business={"level": "none", "experience": None},
        languages=[],
        context={"target_role": False, "ambition": False, "career_change": False},
        contracts=["freelance"],
        degree={"required": "Bac+5", "equivalence": False, "reached": False},
    )
    assert sum(item.malus for item in result.components) == 10
    assert result.total == 0


def test_the_same_facts_give_the_same_score():
    assert score() == score()


# --- Skills -------------------------------------------------------------------


def test_skills_are_weighted_by_level():
    skills = [skill(f"S{number}", "required", "SQL") for number in range(5)]
    component = part("skills", skills=[*skills, skill("dbt", "recommended")])
    # 15 out of 17.
    assert component.points == 35
    assert component.malus == 0
    assert component.reason == (
        "5 sur 6 dans ton profil ; il manque dbt (fortement recommandée)"
    )


def test_one_skill_is_enough_when_the_offer_gives_a_choice():
    skills = [skill("Snowflake/BigQuery", "required", "snowflake")]
    assert part("skills", skills=skills).points == 40


def test_the_english_name_of_a_skill_is_accepted():
    skills = [skill("data modeling", "plus", "Data Modeling")]
    assert part("skills", skills=skills).points == 40


def test_a_skill_absent_from_the_profile_never_counts():
    """Even when the AI says that the profile has it."""
    skills = [skill("SQL", "required", "SQL"), skill("Spark", "required", "Spark")]
    component = part("skills", skills=skills)
    assert component.points == 20
    assert "il manque Spark (requise)" in component.reason


def test_a_skill_written_twice_counts_once_at_its_highest_level():
    skills = [
        skill("dbt", "plus"),
        skill("SQL", "required", "SQL"),
        skill("DBT", "required"),
    ]
    component = part("skills", skills=skills)
    assert component.points == 20
    assert component.reason.count("equise") == 1


# --- Experience ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("years", "points", "malus"),
    [
        (None, 20, 0),
        (1, 20, 0),
        (2, 18, 0),
        (3, 13, 0),
        (4, 9, 0),
        (5, 3, 0),
        (6, 0, 2),
        (8, 0, 2),
        (10, 0, 5),
        (15, 0, 5),
    ],
)
def test_the_first_grid_is_found_again_with_21_months(years, points, malus):
    """The values set by hand for a profile with 1.5 to 2 years of experience."""
    component = part("experience", experience=asked(years))
    assert (component.points, component.malus) == (points, malus)


def test_the_exact_number_of_years_is_enough():
    profile = with_experiences(experience("data-2025-04", "2023-01", "2025-12"))
    component = part("experience", profile, experience=asked(3))
    assert component.points == 20
    assert component.reason == "l'offre demande 3 ans en data, tu as 3 ans"


def test_junior_profiles_accepted():
    component = part("experience", experience=asked(5, junior_accepted=True))
    assert component.points == 20


def test_every_experience_counts_when_the_offer_names_no_field():
    component = part("experience", experience=asked(6, field=None, matching=[]))
    assert component.points == 20
    assert "tu as 6 ans et 9 mois" in component.reason


def test_a_month_worked_in_two_positions_counts_once():
    profile = with_experiences(
        experience("a", "2024-01", "2024-12"),
        experience("b", "2024-07", "2025-06"),
    )
    component = part("experience", profile, experience=asked(2, matching=["a", "b"]))
    assert "tu as 1 an et 6 mois" in component.reason


def test_years_alone_and_missing_dates():
    profile = with_experiences(
        experience("a", "2022-01-15", "2023"),
        experience("b", None, "présent"),
        experience("c", "2024-01", None),
        experience("d", "2027-01", "présent"),
    )
    component = part(
        "experience", profile, experience=asked(2, matching=["a", "b", "c", "d"])
    )
    assert component.points == 20
    assert component.reason.endswith("tu as 2 ans ; sans dates, non compté : b, c")


@pytest.mark.parametrize(
    ("months", "expected"),
    [(0, "0 mois"), (5, "5 mois"), (12, "1 an"), (27, "2 ans et 3 mois")],
)
def test_duration(months, expected):
    assert duration(months) == expected


# --- The other components -----------------------------------------------------


@pytest.mark.parametrize(
    ("level", "cited", "points"),
    [
        ("strong", "hotel-2018-01", 10),
        ("partial", "hotel-2018-01", 5),
        ("none", "hotel-2018-01", 0),
        # No experience cited, or one that does not exist.
        ("strong", None, 0),
        ("strong", "banque-2010-01", 0),
    ],
)
def test_business_must_cite_an_experience_of_the_profile(level, cited, points):
    business = {"level": level, "experience": cited, "reason": "relation client"}
    assert part("business", business=business).points == points


@pytest.mark.parametrize(
    ("profile_language", "reached", "points"),
    [("anglais", True, 5), ("Anglais", False, 0), (None, True, 0), ("Grec", True, 0)],
)
def test_language(profile_language, reached, points):
    languages = [
        {
            "name": "anglais",
            "profile_language": profile_language,
            "level_reached": reached,
        }
    ]
    assert part("language", languages=languages).points == points


def test_one_language_missing_among_two():
    other = {"name": "allemand", "profile_language": None, "level_reached": False}
    component = part("language", languages=[*FACTS["languages"], other])
    assert component.points == 0
    assert component.reason == "niveau non atteint : allemand"


def in_english(**changes) -> dict:
    return {"language": "en", "languages": []} | changes


def test_the_language_of_the_offer_is_asked_when_it_is_not_the_one_of_the_user():
    component = part("language", **in_english())
    assert component.points == 5
    assert component.reason == "niveau atteint : anglais (langue de l'offre)"
    no_english = PROFILE | {"languages": [{"language": "Français"}]}
    assert part("language", no_english, **in_english()).points == 0
    in_french = {"language": "fr", "languages": []}
    assert part("language", **in_french).points == 0


def test_the_language_of_the_offer_is_not_counted_twice():
    english = FACTS["languages"][0] | {"level_reached": False}
    component = part("language", **in_english(languages=[english]))
    assert component.reason == "niveau non atteint : anglais"


def test_an_english_user_is_not_asked_for_english():
    front_matter = {"profil": {"interface_language": "en"}}
    profile = PROFILE | {"front_matter": front_matter}
    assert part("language", profile, **in_english()).points == 0


@pytest.mark.parametrize(
    ("role", "ambition", "change", "points"),
    [
        (False, False, False, 0),
        (False, False, True, 3),
        (True, False, True, 5),
        (True, True, True, 5),
    ],
)
def test_context_counts_the_signals(role, ambition, change, points):
    context = {"target_role": role, "ambition": ambition, "career_change": change}
    assert part("context", context=context).points == points


def test_a_profile_without_ambition_cannot_get_this_signal():
    profile = PROFILE | {"search": PROFILE["search"] | {"long_term_ambition": None}}
    component = part("context", profile)
    assert component.points == 3
    assert component.reason == "correspond à un poste visé"


@pytest.mark.parametrize(
    ("contracts", "points"),
    [(["cdi"], 10), (["freelance", "CDD"], 10), (["stage"], 0), ([], 5)],
)
def test_contract(contracts, points):
    assert part("contract", contracts=contracts).points == points


def test_contract_not_filled_in_the_profile():
    profile = PROFILE | {"search": PROFILE["search"] | {"contract_types": []}}
    component = part("contract", profile)
    assert component.points == 0
    assert "profil.md" in component.reason


@pytest.mark.parametrize(
    ("required", "equivalence", "reached", "points", "malus"),
    [
        (None, False, False, 10, 0),
        ("Bac+5", True, False, 10, 0),
        ("Bac+3", False, True, 10, 0),
        ("Bac+5", False, False, 0, 5),
    ],
)
def test_degree(required, equivalence, reached, points, malus):
    degree = {"required": required, "equivalence": equivalence, "reached": reached}
    component = part("degree", degree=degree)
    assert (component.points, component.malus) == (points, malus)


# --- The grid -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("old", "new", "message"),
    [
        ("points = 40", "points = 50", "font 110, au lieu de 100"),
        ("points = 40", "points = -40", "nombre entier positif, lu « -40 »"),
        ("points = 40", 'points = "40"', "nombre entier positif"),
        ("points = 40", "points 40", "fichier mal écrit"),
        ("plus = 1", "", "il manque « plus » dans [skills.weights]"),
        ("partial = 5", "", "il manque « partial » dans [business]"),
        ("under = 8", "", "seule la dernière ligne"),
        ("under = 2", "under = 9", "du plus petit au plus grand"),
    ],
)
def test_a_mistake_in_the_grid_is_explained(tmp_path, old, new, message):
    text = GRID_PATH.read_text(encoding="utf-8")
    assert old in text
    path = tmp_path / "scoring_grid.toml"
    path.write_text(text.replace(old, new, 1), encoding="utf-8")
    with pytest.raises(GridError) as error:
        load_grid(path)
    assert message in str(error.value)
