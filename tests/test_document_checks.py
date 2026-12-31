"""Tests for the checks of the written texts (issue #28). All fictional."""

import pytest

from job_application_agent.document_checks import (
    all_texts,
    check_written,
    durations_to_check,
    names_skill,
    names_to_check,
    skill_names,
    unknown_names,
    unknown_skills,
)

PROFILE = {
    "skills": [
        {"skill_fr": "SQL", "skill_en": "SQL"},
        {"skill_fr": "Modélisation des données", "skill_en": "Data Modeling"},
        {"skill_fr": "PostgreSQL", "skill_en": None},
    ]
}
FACTS = {
    "skills": [
        {"names": ["sql"], "profile_skill": "SQL"},
        {"names": ["Postgres"], "profile_skill": "PostgreSQL"},
        {"names": ["Snowflake", "PostgreSQL"], "profile_skill": "PostgreSQL"},
        {"names": ["Airflow"], "profile_skill": None},
    ]
}
NAMES = skill_names(PROFILE, FACTS)


def test_each_skill_is_known_by_all_its_names():
    assert NAMES == {
        "SQL": ["SQL"],
        "Modélisation des données": ["Modélisation des données", "Data Modeling"],
        "PostgreSQL": ["PostgreSQL", "Postgres"],
        "Snowflake": ["Snowflake"],
        "Airflow": ["Airflow"],
    }


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Pipeline SQL", []),
        ("Pipeline SQL sur Postgres", []),
        ("MODELISATION DES DONNEES en SQL", []),
        ("Pipeline SQL orchestré avec Airflow", ["Airflow"]),
        ("Pipeline sql sur Snowflake", ["Snowflake"]),
    ],
)
def test_a_skill_absent_from_the_source_is_found(text, expected):
    source = "Pipeline SQL et data modeling sur PostgreSQL"
    assert unknown_skills(text, source, NAMES) == expected


@pytest.mark.parametrize(
    ("name", "text", "expected"),
    [
        ("R", "Analyses en R et Python", True),
        ("R", "Équipe R&D", False),
        ("R", "un r minuscule", False),
        ("C", "Programmes en C++", False),
        ("Go", "Ready to go", False),
        ("Excel", "tableaux excel", True),
    ],
)
def test_a_short_name_is_not_found_in_a_common_word(name, text, expected):
    assert names_skill(name, text) is expected


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("Un CV — clair", "tiret long"),
        ("Deux  espaces", "espaces en double"),
        ("Un mot **important**", "gras"),
        ("Un mot *important*", "italique"),
        ("Gain de [XX ?] heures", "repère"),
        ("Une ligne\nde trop", "retour à la ligne"),
        ("12 tableaux", "le nombre 12"),
        ("Orchestré avec Airflow", "« Airflow »"),
    ],
)
def test_each_problem_is_named(text, message):
    (problem,) = check_written(text, "Pipeline SQL", NAMES)
    assert message in problem


def test_a_text_with_the_facts_of_its_source_is_accepted():
    source = "Suivi de 825 000 ventes en SQL, +30 %"
    assert check_written("Plus de 825,000 ventes suivies, 30%", source, NAMES) == []


def test_a_duration_is_left_to_the_user_only_when_allowed():
    text, source = "6 ans d'expérience et 40 tests", "40 tests"
    assert check_written(text, source, NAMES, allow_durations=True) == []
    assert durations_to_check(text, source) == ["6 ans"]
    assert durations_to_check(text, "6 tableaux") == ["6 ans"]
    assert durations_to_check(text, "6 years in sales") == []
    assert check_written(text, source, NAMES) == [
        "le nombre 6 n'est pas dans la source"
    ]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Un flux Kafka vers PostgreSQL", ["Kafka"]),
        ("Un flux d'événements avec Kafka, puis Kafka encore", ["Kafka"]),
        ("Des tests avec Monte Carlo et Node.js.", ["Monte Carlo", "Node.js"]),
        ("Des tests avec Soda, Kafka", ["Soda", "Kafka"]),
        # The first word has a capital letter anyway, unless it has another one.
        ("Chaque jour, un flux. Grâce à lui, tout va bien.", []),
        ("PySpark lit les ventes. MLflow suit les modèles.", ["PySpark", "MLflow"]),
        ("Des tâches lancées par n8n", ["n8n"]),
        # Accents, case and plural do not make another name.
        ("Pour les Analytics Engineers, en postgresql", []),
        # These words are not names in English.
        ("In short, I joined in March and work on Monday", []),
        ("Plus de 825k lignes et 3D", []),
    ],
)
def test_a_name_absent_from_the_profile_is_found(text, expected):
    assert unknown_names(text, "Analytics Engineer, PostgreSQL") == expected


def test_the_known_limits_of_the_names():
    # Documented: only the offer makes these tools known (`unknown_skills`).
    assert unknown_names("Kafka lit les ventes avec pandas", "") == []


def test_a_name_to_check_says_where_it_is():
    assert names_to_check("la lettre", "Un flux Kafka", "SQL") == [
        "« Kafka », dans la lettre, n'est pas dans ton profil : est-ce vrai ?"
    ]


def test_all_texts_reads_lists_and_objects():
    assert all_texts({"a": "un", "b": ["deux", {"c": "trois"}, None, 4]}) == (
        "un\ndeux\ntrois"
    )


@pytest.mark.parametrize(
    ("offer", "text"),
    [
        (["APIs", "webhooks"], "I connect systems with APIs"),
        (["APIs"], "I connect systems with APIs"),
        (["API"], "I call an API"),
        # The profile holds the plural.
        (["Data Pipeline"], "I built a data pipeline"),
    ],
)
def test_a_plural_is_the_same_skill(offer, text):
    skills = [
        {"skill_fr": "API", "skill_en": "API"},
        {"skill_fr": "Pipelines de données", "skill_en": "Data Pipelines"},
    ]
    facts = {"skills": [{"names": offer, "profile_skill": None}]}
    source = "Un script appelle une API. Data Pipelines."
    assert unknown_skills(text, source, skill_names({"skills": skills}, facts)) == []


def test_another_skill_of_the_choice_is_still_unknown():
    profile = {"skills": [{"skill_fr": "API", "skill_en": "API"}]}
    facts = {"skills": [{"names": ["APIs", "webhooks"], "profile_skill": "API"}]}
    names = skill_names(profile, facts)
    assert unknown_skills("APIs and webhooks", "une API", names) == ["webhooks"]


@pytest.mark.parametrize("names", [("SAS", "SA"), ("JS", "J"), ("AWS", "AW")])
def test_a_short_name_is_never_a_plural(names):
    held, asked = names
    profile = {"skills": [{"skill_fr": held, "skill_en": held}]}
    facts = {"skills": [{"names": [asked], "profile_skill": None}]}
    assert list(skill_names(profile, facts)) == [held, asked]
