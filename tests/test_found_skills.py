"""Tests for the skills found in experience and project texts (issue #75).

Every value comes from fictional fixtures.
"""

import json
from pathlib import Path

import pytest

from job_application_agent.entries_writer import allowed_skills, stack_line
from job_application_agent.found_skills import (
    entry_texts,
    known_names,
    mentions,
    sort_found_skills,
)
from job_application_agent.profile_writer import skills_section
from job_application_agent.text_checks import check_texts, check_update_texts

FIXTURES = Path(__file__).parent / "fixtures"
EXPERIENCE = "exemple-sa-2024-03"
PROJECT = "suivi-des-ventes"


@pytest.fixture
def profile():
    """The fictional profile, whose experience text names PySpark and C++."""
    data = json.loads((FIXTURES / "profile_data_fictif.json").read_text("utf-8"))
    data["experiences"][0]["description"]["value"] = (
        "Pipeline construit avec PySpark, puis module de calcul en C++."
    )
    return data


def found(name, *entries, name_en="EN"):
    return {"name": name, "name_fr": name, "name_en": name_en, "found_in": [*entries]}


def kept_names(result):
    return [skill["name"] for skill in result.kept]


# --- Whole words --------------------------------------------------------------


@pytest.mark.parametrize(
    "name, text, expected",
    [
        ("PySpark", "Pipeline construit avec PySpark.", True),
        ("pyspark", "Pipeline construit avec PySpark.", True),
        ("C++", "Module en C++ et Python.", True),
        ("Node.js", "API écrite en Node.js.", True),
        ("R", "Recherche et reporting.", False),
        ("Go", "Google Analytics.", False),
        ("Spark", "Pipeline PySpark.", False),
        ("Excel", "", False),
        ("Excel", None, False),
        ("  ", "Texte.", False),
    ],
)
def test_mentions_whole_words_only(name, text, expected):
    assert mentions(name, text) is expected


def test_entry_texts_join_title_and_description(profile):
    texts = entry_texts(profile)
    assert "Data Analyst" in texts[EXPERIENCE]
    assert "PySpark" in texts[EXPERIENCE]
    assert texts["analyse-rh"] == "Analyse RH"


def test_entry_texts_keep_only_given_ids(profile):
    assert list(entry_texts(profile, [PROJECT])) == [PROJECT]


# --- Sorting ------------------------------------------------------------------


def test_skill_named_in_the_text_is_kept_never_featured(profile):
    result = sort_found_skills(
        profile, {"found_skills": [found("PySpark", EXPERIENCE)]}
    )
    assert result.kept == [
        {
            "name": "PySpark",
            "name_fr": "PySpark",
            "name_en": "EN",
            "found_in": [EXPERIENCE],
        }
    ]
    assert "featured" not in result.kept[0]
    assert result.rejected == []


def test_skill_absent_from_the_text_is_rejected(profile):
    result = sort_found_skills(
        profile, {"found_skills": [found("Airflow", EXPERIENCE)]}
    )
    assert result.kept == []
    assert result.rejected == [
        ("found_skills[1]", f"« Airflow » absent du texte de {EXPERIENCE}, retiré"),
        ("found_skills[1]", "« Airflow » absent des textes de l'archive, ignoré"),
    ]


def test_entry_that_does_not_name_the_skill_is_removed(profile):
    ai = {"found_skills": [found("PySpark", EXPERIENCE, PROJECT)]}
    result = sort_found_skills(profile, ai)
    assert result.kept[0]["found_in"] == [EXPERIENCE]
    assert result.rejected == [
        ("found_skills[1]", f"« PySpark » absent du texte de {PROJECT}, retiré")
    ]


def test_skill_already_in_the_archive_is_ignored_silently(profile):
    profile["experiences"][0]["description"]["value"] += " Requêtes SQL."
    result = sort_found_skills(profile, {"found_skills": [found("sql", EXPERIENCE)]})
    assert result.kept == []
    assert result.rejected == []


def test_same_skill_twice_becomes_one(profile):
    profile["projects"][0]["description"]["value"] += " Calculs PySpark."
    ai = {
        "found_skills": [
            found("PySpark", EXPERIENCE),
            found("pyspark", PROJECT, EXPERIENCE),
        ]
    }
    result = sort_found_skills(profile, ai)
    assert kept_names(result) == ["PySpark"]
    assert result.kept[0]["found_in"] == [EXPERIENCE, PROJECT]


def test_missing_french_name_falls_back_on_the_name(profile):
    skill = {"name": "C++", "name_en": "C++", "found_in": [EXPERIENCE]}
    result = sort_found_skills(profile, {"found_skills": [skill]})
    assert result.kept[0]["name_fr"] == "C++"


def test_no_found_skills_gives_nothing(profile):
    result = sort_found_skills(profile, {})
    assert result.kept == []
    assert result.rejected == []


def test_with_ids_only_these_entries_count(profile):
    ai = {"found_skills": [found("PySpark", EXPERIENCE)]}
    result = sort_found_skills(profile, ai, ids=[PROJECT])
    assert result.kept == []
    assert result.rejected[0] == (
        "found_skills[1]",
        f"« {EXPERIENCE} » n'est pas une nouvelle entrée, retiré",
    )


# --- check-texts --------------------------------------------------------------


def problems_of(profile, ai):
    return [str(problem) for problem in check_texts(profile, ai)]


@pytest.mark.parametrize(
    "found_skills, message",
    [
        ("PySpark", "ai_texts.json · found_skills : type invalide (attendu : liste)"),
        (
            ["PySpark"],
            "found_skills[1] · found_skills : type invalide (attendu : objet)",
        ),
        (
            [{"found_in": []}],
            "found_skills[1] · name : type invalide (attendu : texte)",
        ),
        (
            [{"name": "PySpark"}],
            "found_skills[1] · found_in : type invalide (attendu : liste de textes)",
        ),
        (
            [{"name": "PySpark", "found_in": ["inconnu"]}],
            "found_skills[1] · found_in : identifiant inconnu : « inconnu »",
        ),
    ],
)
def test_wrong_structure_is_blocking(profile, found_skills, message):
    problems = check_texts(profile, {"found_skills": found_skills})
    assert f"- {message}" in [str(problem) for problem in problems]
    assert all(problem.blocking for problem in problems)


def test_rejected_skill_is_listed_never_blocking(profile):
    problems = check_texts(profile, {"found_skills": [found("Airflow", EXPERIENCE)]})
    rejected = [p for p in problems if "Airflow" in p.message]
    assert len(rejected) == 2
    assert not any(p.blocking or p.alert for p in rejected)


def test_kept_skill_without_english_name_is_flagged(profile):
    ai = {"found_skills": [found("PySpark", EXPERIENCE, name_en=None)]}
    assert "- found_skills « PySpark » · name_en : texte manquant" in problems_of(
        profile, ai
    )


def test_kept_skill_with_both_names_gives_no_problem(profile):
    ai = {"found_skills": [found("PySpark", EXPERIENCE)]}
    assert not [p for p in problems_of(profile, ai) if "found_skills" in p]


def test_update_mode_only_searches_new_entries(profile):
    plan = {"new_experiences": [], "new_projects": [PROJECT], "new_skills": []}
    ai = {"found_skills": [found("PySpark", EXPERIENCE)]}
    problems = [str(p) for p in check_update_texts(profile, ai, plan)]
    assert (
        f"- found_skills[1] · name : « {EXPERIENCE} » n'est pas une nouvelle entrée, "
        "retiré"
    ) in problems


# --- profil.md and projets.md -------------------------------------------------


def test_known_names_hold_the_names_given_by_the_ai(profile):
    ai = json.loads((FIXTURES / "ai_texts_fictif.json").read_text("utf-8"))
    names = known_names(profile, ai)
    assert {"statistiques", "statistics", "microsoft power bi"} <= names


def test_english_name_of_an_archive_skill_is_not_found_again(profile):
    ai = json.loads((FIXTURES / "ai_texts_fictif.json").read_text("utf-8"))
    profile["experiences"][0]["description"]["value"] += " Statistics."
    ai["found_skills"] = [found("Statistics", EXPERIENCE)]
    assert sort_found_skills(profile, ai).kept == []


@pytest.fixture
def ai_texts():
    """The fictional AI texts, with PySpark found in the experience."""
    texts = json.loads((FIXTURES / "ai_texts_fictif.json").read_text("utf-8"))
    texts["found_skills"] = [found("PySpark", EXPERIENCE, name_en="PySpark")]
    return texts


def test_found_skill_is_written_after_the_archive_skills(profile, ai_texts):
    lines = skills_section(profile, ai_texts)
    assert lines[-1] == (
        f"| PySpark | PySpark | non <!-- src: ai, trouvée dans {EXPERIENCE} --> |"
    )
    assert "Statistiques" in lines[-2]


def test_found_skill_is_never_featured(profile, ai_texts):
    ai_texts["found_skills"][0]["featured"] = True
    assert "| PySpark | PySpark | non " in skills_section(profile, ai_texts)[-1]


def test_rejected_skill_is_not_written(profile, ai_texts):
    ai_texts["found_skills"] = [found("Airflow", EXPERIENCE)]
    assert not any("Airflow" in line for line in skills_section(profile, ai_texts))


def test_found_skill_alone_still_gives_a_table(profile, ai_texts):
    profile["skills"] = []
    ai_texts["skills"] = []
    lines = skills_section(profile, ai_texts)
    assert lines[2].startswith("| Compétence (FR)")
    assert "PySpark" in lines[-1]


def test_found_skill_is_accepted_in_a_stack(profile, ai_texts):
    allowed = allowed_skills(profile, ai_texts)
    assert stack_line(["Python", "pyspark", "Airflow"], allowed) == "Python · PySpark"


def test_found_skill_in_a_stack_is_not_flagged(profile, ai_texts):
    ai_texts["projects"][PROJECT]["stack"] = ["PySpark"]
    stack_problems = [p for p in check_texts(profile, ai_texts) if p.field == "stack"]
    assert stack_problems == []
