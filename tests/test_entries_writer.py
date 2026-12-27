"""Tests for `experiences.md` and `projets.md`. Every value is fictional."""

import json
from pathlib import Path

import pytest

from job_application_agent.entries_writer import (
    bilingual,
    render_experiences,
    render_projects,
    without_emojis,
)

FIXTURES = Path(__file__).parent / "fixtures"
GENERATED_ON = "2026-12-03"
SRC_POSITIONS = "<!-- src: linkedin, Positions.csv -->"
SRC_PROJECTS = "<!-- src: linkedin, Projects.csv -->"


def load(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


@pytest.fixture
def profile():
    return load("profile_data_fictif.json")


@pytest.fixture
def answers():
    return load("onboarding_answers_fictif.json")


@pytest.fixture
def ai():
    return load("ai_texts_fictif.json")


def experiences(profile, answers, ai):
    return render_experiences(profile, answers, ai, GENERATED_ON)


def projects(profile, answers, ai):
    return render_projects(profile, answers, ai, GENERATED_ON)


# --- Shared rules -------------------------------------------------------------


@pytest.mark.parametrize("render", [render_experiences, render_projects])
def test_files_start_with_the_same_front_matter_as_profil(render, profile, answers, ai):
    text = render(profile, answers, ai, GENERATED_ON)
    assert text.startswith(
        "---\nschema_version: 1\ninterface_language: fr\n"
        "archive_date: 2026-11-16\ngenerated_on: 2026-12-03\nreviewed: false\n---\n"
    )
    assert "> **À propos de ce fichier**" in text


def test_version_identical_to_the_archive_comes_from_the_archive():
    assert bilingual("Data Analyst", "SRC", "Analyste de données", "Data Analyst") == [
        ("Analyste de données", "<!-- src: ai -->"),
        ("Data Analyst", "SRC"),
    ]


def test_ai_never_fills_a_value_missing_from_the_archive():
    assert bilingual(None, "SRC", "Lyon", "Lyon") == [
        ("[À COMPLÉTER]", "SRC"),
        ("[À COMPLÉTER]", "SRC"),
    ]


def test_without_ai_the_archive_value_stays_in_french():
    assert bilingual("Data Analyst", "SRC", None, None) == [
        ("Data Analyst", "SRC"),
        ("[À COMPLÉTER]", "<!-- src: ai -->"),
    ]


def test_missing_ai_version_is_to_complete():
    assert bilingual("Data Analyst", "SRC", "Analyste de données", "") == [
        ("Analyste de données", "<!-- src: ai -->"),
        ("[À COMPLÉTER]", "<!-- src: ai -->"),
    ]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("📊 Suivi des ventes", "Suivi des ventes"),
        ("Suivi 🚀 des ventes ✨", "Suivi des ventes"),
        ("❤️ Données", "Données"),
        ("Café & Co.", "Café & Co."),
        ("🚀", None),
        (None, None),
    ],
)
def test_without_emojis(text, expected):
    assert without_emojis(text) == expected


# --- experiences.md -----------------------------------------------------------


def test_experience_heading_has_its_identifier_and_company(profile, answers, ai):
    assert "### exemple-sa-2024-03 : Exemple SA" in experiences(profile, answers, ai)


def test_experience_fields_carry_their_source(profile, answers, ai):
    text = experiences(profile, answers, ai)
    assert f"- Poste (FR) : Data Analyst {SRC_POSITIONS}" in text
    assert f"- Poste (EN) : Data Analyst {SRC_POSITIONS}" in text
    assert f"- Lieu (FR) : Lyon {SRC_POSITIONS}" in text
    assert f"- Début : 2024-03 {SRC_POSITIONS}" in text
    assert "- Afficher : oui <!-- src: user -->" in text


def test_french_job_title_is_never_translated(profile, answers, ai):
    ai["experiences"]["exemple-sa-2024-03"]["title_fr"] = "Analyste de données"
    text = experiences(profile, answers, ai)
    assert f"- Poste (FR) : Data Analyst {SRC_POSITIONS}" in text
    assert "Analyste de données" not in text


def test_french_archive_title_is_translated_in_english_only(profile, answers, ai):
    profile["experiences"][0]["title"]["value"] = "Réceptionniste"
    ai["experiences"]["exemple-sa-2024-03"]["title_en"] = "Receptionist"
    text = experiences(profile, answers, ai)
    assert f"- Poste (FR) : Réceptionniste {SRC_POSITIONS}" in text
    assert "- Poste (EN) : Receptionist <!-- src: ai -->" in text


def test_empty_experience_end_date_is_present(profile, answers, ai):
    assert f"- Fin : présent {SRC_POSITIONS}" in experiences(profile, answers, ai)


def test_missing_experience_start_date_is_to_complete(profile, answers, ai):
    profile["experiences"][0]["start"]["value"] = None
    text = experiences(profile, answers, ai)
    assert f"- Début : [À COMPLÉTER] {SRC_POSITIONS}" in text


def test_full_text_is_kept_as_source_material(profile, answers, ai):
    text = experiences(profile, answers, ai)
    assert f"**Texte complet** {SRC_POSITIONS}\nTableaux de bord" in text


def test_bullets_are_numbered_by_the_code(profile, answers, ai):
    text = experiences(profile, answers, ai)
    assert "**Banque de points** <!-- src: ai -->" in text
    assert (
        "- `b1` FR : Conception de tableaux de bord pour les équipes commerciales\n"
        "- `b1` EN : Designed dashboards for the sales teams\n"
        "- `b2` FR :"
    ) in text
    assert "- `b3` EN : Cut manual reporting by [CHIFFRE ?] hours a week" in text
    assert "`b4`" not in text


def test_missing_bullet_translation_is_to_complete(profile, answers, ai):
    ai["experiences"]["exemple-sa-2024-03"]["bullets"][0]["en"] = ""
    text = experiences(profile, answers, ai)
    assert "- `b1` EN : [À COMPLÉTER]" in text


def test_position_without_text_gets_no_bullets(profile, answers, ai):
    profile["experiences"][0]["description"]["value"] = None
    text = experiences(profile, answers, ai)
    assert "**Banque de points** <!-- src: ai -->\n- [À COMPLÉTER]" in text
    assert "- `b1` FR" not in text
    assert f"**Texte complet** {SRC_POSITIONS}\naucun" in text


def test_position_without_text_keeps_its_title_and_location(profile, answers, ai):
    entry = profile["experiences"][0]
    entry["description"]["value"] = None
    entry["title"]["value"] = "Assistant data"
    ai["experiences"][entry["id"]] = {
        "title_en": "Data Assistant",
        "location_fr": "Lyon, France",
        "location_en": "Lyon, France",
    }
    text = experiences(profile, answers, ai)
    assert "- Poste (EN) : Data Assistant <!-- src: ai -->" in text
    assert "- Lieu (FR) : Lyon, France" in text
    assert "- Lieu (EN) : Lyon, France" in text


def test_experience_without_ai_texts(profile, answers):
    text = experiences(profile, answers, {})
    assert f"- Poste (FR) : Data Analyst {SRC_POSITIONS}" in text
    assert "- Poste (EN) : [À COMPLÉTER] <!-- src: ai -->" in text
    assert "**Banque de points** <!-- src: ai -->\n- [À COMPLÉTER]" in text


def test_experiences_keep_the_archive_order(profile, answers, ai):
    older = json.loads(json.dumps(profile["experiences"][0]))
    older["id"] = "ancienne-sarl-2019-01"
    older["company"]["value"] = "Ancienne SARL"
    profile["experiences"].append(older)
    text = experiences(profile, answers, ai)
    assert text.index("exemple-sa-2024-03") < text.index("ancienne-sarl-2019-01")


def test_no_experience(profile, answers, ai):
    profile["experiences"] = []
    assert "Aucune expérience dans l'archive." in experiences(profile, answers, ai)


# --- projets.md ---------------------------------------------------------------


def test_project_heading_uses_the_french_name(profile, answers, ai):
    text = projects(profile, answers, ai)
    assert "### suivi-des-ventes : Suivi des ventes" in text


def test_project_name_identical_to_the_archive_without_emojis(profile, answers, ai):
    text = projects(profile, answers, ai)
    assert f"- Nom (FR) : Suivi des ventes {SRC_PROJECTS}" in text
    assert "- Nom (EN) : Sales Tracker <!-- src: ai -->" in text


def test_project_dates_and_link(profile, answers, ai):
    text = projects(profile, answers, ai)
    assert f"- Début : 2025-01 {SRC_PROJECTS}" in text
    assert f"- Fin : 2025-03 {SRC_PROJECTS}" in text
    assert (
        f"- Lien : https://github.com/camille-martin/suivi-ventes {SRC_PROJECTS}"
        in text
    )


def test_missing_project_values_are_none_not_to_complete(profile, answers, ai):
    text = projects(profile, answers, ai)
    entry = text[text.index("### analyse-rh") :]
    assert f"- Début : aucun {SRC_PROJECTS}" in entry
    assert f"- Fin : aucun {SRC_PROJECTS}" in entry
    assert f"- Lien : aucun {SRC_PROJECTS}" in entry


def test_project_with_a_start_and_no_end_is_present(profile, answers, ai):
    profile["projects"][0]["end"]["value"] = None
    text = projects(profile, answers, ai)
    assert f"- Fin : présent {SRC_PROJECTS}" in text


def test_stack_keeps_only_skills_of_the_profile(profile, answers, ai):
    text = projects(profile, answers, ai)
    assert "- Stack : Python · Power BI <!-- src: ai -->" in text
    assert "Kubernetes" not in text


def test_stack_accepts_the_english_name_of_a_skill(profile, answers, ai):
    ai["projects"]["suivi-des-ventes"]["stack"] = ["Statistics"]
    text = projects(profile, answers, ai)
    assert "- Stack : Statistics <!-- src: ai -->" in text


def test_stack_writes_an_archive_or_merged_name_as_shown(profile, answers, ai):
    python = next(skill for skill in ai["skills"] if skill["name"] == "Python")
    python["name_fr"] = python["name_en"] = "Python 3"
    ai["projects"]["suivi-des-ventes"]["stack"] = ["Microsoft Power BI", "python"]
    text = projects(profile, answers, ai)
    assert "- Stack : Power BI · Python 3 <!-- src: ai -->" in text


def test_empty_stack_is_to_complete(profile, answers, ai):
    ai["projects"]["suivi-des-ventes"]["stack"] = ["Kubernetes"]
    text = projects(profile, answers, ai)
    assert "- Stack : [À COMPLÉTER] <!-- src: ai -->" in text


def test_project_summaries(profile, answers, ai):
    text = projects(profile, answers, ai)
    assert "**Résumé (FR)** <!-- src: ai -->\nTableau de bord des ventes" in text
    assert "**Résumé (EN)** <!-- src: ai -->\nSales dashboard" in text


def test_project_without_text_gets_no_summary_and_no_stack(profile, answers, ai):
    text = projects(profile, answers, ai)
    entry = text[text.index("### analyse-rh") :]
    assert "Résumé inventé" not in entry
    assert "- Stack : [À COMPLÉTER] <!-- src: ai -->" in entry
    assert "**Résumé (FR)** <!-- src: ai -->\n[À COMPLÉTER]" in entry


def test_no_project(profile, answers, ai):
    profile["projects"] = []
    assert "Aucun projet dans l'archive." in projects(profile, answers, ai)
