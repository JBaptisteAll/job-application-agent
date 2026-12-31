"""Tests for the score of a job offer (issue #29). Every value is fictional."""

import copy
from datetime import date

import pytest

from job_application_agent.language import set_language
from job_application_agent.scoring import (
    GRID_PATH,
    GridError,
    duration,
    load_grid,
    score_offer,
    with_best_choices,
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
    "projects": [],
}
# SQL is used in a position: it counts in full.
PROFILE["experiences"][0]["full_text"] = "Requêtes SQL"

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
    "degree": {"required": "Bac+3", "equivalence": False, "reached": True},
}
# What an offer that asks for nothing gives.
NOTHING = {
    "skills": [],
    "experience": {
        "years": None,
        "junior_accepted": False,
        "field": None,
        "matching": [],
    },
    "business": {"level": "none", "experience": None, "reason": None},
    "languages": [],
    "context": {"target_role": False, "ambition": False, "career_change": False},
    "contracts": [],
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
    assert [item.points for item in result.components] == [40, 20, 10, 5, 10]
    assert result.unproven == []
    assert all(item.points == item.maximum for item in result.components)
    assert all(item.label and item.reason for item in result.components)


def test_an_offer_that_asks_for_nothing_gets_no_score():
    result = score(**NOTHING)
    assert result.total is None
    assert all(item.maximum == 0 for item in result.components)


def test_what_the_offer_does_not_ask_gives_no_points():
    # Half of the skills: 50, whatever the offer leaves out (issue #117).
    skills = [skill("SQL", "required", "SQL"), skill("Spark", "required")]
    assert score(**NOTHING | {"skills": skills}).total == 50


def test_the_contract_and_the_wishes_do_not_change_the_score():
    result = score(contracts=["stage"], context=NOTHING["context"])
    assert result.total == 100
    assert result.outside == {
        "contract": "stage, alors que tu cherches CDI ou CDD",
        "context": "ne correspond à aucun de tes postes visés",
    }


def test_the_total_is_never_below_zero():
    result = score(
        **NOTHING
        | {
            "skills": [skill("Scala", "required")],
            "experience": asked(12),
            "degree": {"required": "Bac+5", "equivalence": False, "reached": False},
        }
    )
    assert sum(item.malus for item in result.components) == 10
    assert result.total == 0


def test_the_same_facts_give_the_same_score():
    assert score() == score()


# --- Skills -------------------------------------------------------------------


def proven_in(section: str, **texts) -> dict:
    """The profile, with a skill named in one entry only."""
    experiences = [experience("data-2025-04", "2025-04", "présent")]
    entries = {"experiences": experiences, "projects": []}
    entries[section] = [*entries[section], experience("x", None, None) | texts]
    return PROFILE | entries


@pytest.mark.parametrize(
    ("profile", "points"),
    [
        (proven_in("experiences", full_text="Un entrepôt SNOWFLAKE"), 40),
        (proven_in("experiences", bullets=[{"fr": "Snowflake", "en": None}]), 40),
        (proven_in("projects", stack=["Python", "Snowflake"]), 30),
        (proven_in("projects", summary_en="Built on Snowflake"), 30),
        # The name of a company or a link proves nothing.
        (proven_in("projects", url="https://example.com/snowflake"), 16),
        (proven_in("experiences", company="Snowflake"), 16),
        (proven_in("projects", stack=["Snow"]), 16),
    ],
)
def test_a_skill_counts_by_its_best_proof(profile, points):
    skills = [skill("Snowflake/BigQuery", "required", "Snowflake")]
    assert part("skills", profile, skills=skills).points == points
    unproven = score(profile, skills=skills).unproven
    assert unproven == (["Snowflake"] if points == 16 else [])


def test_a_skill_is_proven_under_any_of_its_names():
    english = proven_in("experiences", full_text="Data modeling for sales")
    skills = [skill("data model", "required", "Modélisation des données")]
    assert part("skills", english, skills=skills).points == 40
    # The offer writes it in its own way, and gives no choice.
    as_offer = proven_in("experiences", full_text="A clean data model")
    assert part("skills", as_offer, skills=skills).points == 40
    # With a choice, a part of the name of the profile is the same tool.
    azure = proven_in("experiences", full_text="Un data lake sur Azure") | {
        "skills": [{"skill_fr": "Microsoft Azure", "skill_en": "Microsoft Azure"}]
    }
    skills = [skill("AWS/Azure", "required", "Microsoft Azure")]
    assert part("skills", azure, skills=skills).points == 40
    # The other name is another tool.
    other = proven_in("experiences", full_text="Tables BigQuery")
    skills = [skill("Snowflake/BigQuery", "required", "Snowflake")]
    assert part("skills", other, skills=skills).points == 16


def test_a_skill_that_answers_two_needs_keeps_its_best_proof():
    profile = proven_in("experiences", full_text="Mise en place de la CI/CD")
    skills = [
        skill("DataOps", "required", "SQL") | {"names": ["CI/CD"]},
        skill("tests", "required", "SQL"),
    ]
    assert part("skills", profile, skills=skills).points == 40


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
    skills = [skill("SQL/BigQuery", "required", "sql")]
    assert part("skills", skills=skills).points == 40


@pytest.mark.parametrize("linked", ["AWS", "Microsoft Azure"])
def test_the_best_proven_skill_of_a_choice_is_taken(linked):
    # The AI linked one, then the other: the score must not change (#32).
    profile = copy.deepcopy(PROFILE)
    profile["skills"] += [
        {"skill_fr": "AWS", "skill_en": "AWS"},
        {"skill_fr": "Microsoft Azure", "skill_en": "Microsoft Azure"},
    ]
    profile["experiences"][0]["full_text"] = "Data lake sur Azure"
    facts = {"skills": [skill("AWS/GCP/Azure", "required", linked)]}
    chosen = with_best_choices(facts, profile)["skills"][0]
    assert chosen["profile_skill"] == "Microsoft Azure"
    assert facts["skills"][0]["profile_skill"] == linked


def test_a_choice_without_a_link_or_a_single_name_is_not_changed():
    # "Looker or Metabase" covered by Power BI: no other name to choose from.
    facts = {
        "skills": [
            skill("Looker/Metabase", "required", "SQL"),
            skill("Kafka/SQL", "required"),
            skill("SQL", "required", "SQL"),
        ]
    }
    assert with_best_choices(facts, PROFILE) == facts


def test_the_english_name_of_a_skill_is_accepted():
    skills = [skill("data modeling", "plus", "Data Modeling")]
    component = part("skills", skills=skills)
    assert component.reason == "1 sur 1 dans ton profil"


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


@pytest.mark.parametrize("changes", [{"junior_accepted": True}, {"years": None}])
def test_years_not_really_asked_are_not_counted(changes):
    component = part("experience", experience=asked(5) | changes)
    assert (component.points, component.maximum, component.malus) == (0, 0, 0)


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
    ("level", "cited", "points", "maximum"),
    [
        ("strong", "hotel-2018-01", 10, 10),
        ("partial", "hotel-2018-01", 5, 10),
        # Asked, and absent from the profile.
        ("missing", None, 0, 10),
        # Not asked: it leaves the calculation.
        ("none", None, 0, 0),
        # No experience cited, or one that does not exist.
        ("strong", None, 0, 10),
        ("strong", "banque-2010-01", 0, 10),
    ],
)
def test_business_must_cite_an_experience_of_the_profile(level, cited, points, maximum):
    business = {"level": level, "experience": cited, "reason": "relation client"}
    component = part("business", business=business)
    assert (component.points, component.maximum) == (points, maximum)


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
    assert part("language", **in_french).maximum == 0


def test_the_language_of_the_offer_is_not_counted_twice():
    english = FACTS["languages"][0] | {"level_reached": False}
    component = part("language", **in_english(languages=[english]))
    assert component.reason == "niveau non atteint : anglais"


ENGLISH_ASKED = FACTS["languages"][0]
FRENCH_ASKED = {
    "name": "français",
    "profile_language": "Français",
    "level_reached": True,
    "quote": "Français courant",
}


@pytest.mark.parametrize("written", ["fr", "en"])
@pytest.mark.parametrize(
    "asked", [[], [ENGLISH_ASKED], [FRENCH_ASKED], [FRENCH_ASKED, ENGLISH_ASKED]]
)
def test_the_interface_language_never_changes_the_score(written, asked):
    results = []
    for language in ("fr", "en"):
        set_language(language)
        front_matter = {"profil": {"interface_language": language}}
        found = score(
            PROFILE | {"front_matter": front_matter}, language=written, languages=asked
        )
        points = [(item.points, item.maximum, item.malus) for item in found.components]
        results.append((found.total, points))
    assert results[0] == results[1]


def test_french_asked_in_words_is_not_counted_when_the_profile_holds_it():
    known = PROFILE | {"languages": [{"language": "Français"}]}
    assert part("language", known, languages=[FRENCH_ASKED]).maximum == 0
    # A user who does not speak French must see it.
    missing = FRENCH_ASKED | {"profile_language": None, "level_reached": False}
    unknown = PROFILE | {"languages": [{"language": "Anglais"}]}
    component = part("language", unknown, languages=[missing])
    assert (component.points, component.maximum) == (0, 5)
    assert component.reason == "niveau non atteint : français"


def test_the_signals_are_shown_beside_the_score():
    context = {"target_role": True, "ambition": True, "career_change": True}
    assert score(context=context).outside["context"] == (
        "correspond à un poste visé, mène vers l'ambition à long terme, ouvert aux "
        "reconversions"
    )
    # A profile without ambition cannot get this signal.
    profile = PROFILE | {"search": PROFILE["search"] | {"long_term_ambition": None}}
    assert score(profile).outside["context"] == "correspond à un poste visé"


@pytest.mark.parametrize(
    ("contracts", "expected"),
    [
        (["cdi"], "cdi, recherché"),
        (["freelance", "CDD"], "freelance ou CDD, recherché"),
        (["stage"], "stage, alors que tu cherches CDI ou CDD"),
        ([], "non précisé dans l'offre, à vérifier"),
    ],
)
def test_the_contract_is_shown_beside_the_score(contracts, expected):
    assert score(contracts=contracts).outside["contract"] == expected


def test_contract_not_filled_in_the_profile():
    profile = PROFILE | {"search": PROFILE["search"] | {"contract_types": []}}
    assert "profil.md" in score(profile).outside["contract"]


@pytest.mark.parametrize(
    ("required", "equivalence", "reached", "points", "maximum", "malus"),
    [
        (None, False, False, 0, 0, 0),
        ("Bac+5", True, False, 10, 10, 0),
        ("Bac+3", False, True, 10, 10, 0),
        ("Bac+5", False, False, 0, 10, 5),
    ],
)
def test_degree(required, equivalence, reached, points, maximum, malus):
    degree = {"required": required, "equivalence": equivalence, "reached": reached}
    component = part("degree", degree=degree)
    found = (component.points, component.maximum, component.malus)
    assert found == (points, maximum, malus)


# --- The grid -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("old", "new", "message"),
    [
        ("points = 40", "points = 0", "[skills] doivent dépasser 0"),
        ("version = 2", "", "il manque « version »"),
        ("project = 75", "", "il manque « project » dans [skills.proof]"),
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
