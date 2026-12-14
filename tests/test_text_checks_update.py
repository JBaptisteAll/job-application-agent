"""Tests for `check-texts --update` (issue #24). Every value is fictional."""

import copy
import json
from pathlib import Path

import pytest

from job_application_agent.paths import (
    AI_TEXTS_PATH,
    PROFILE_DATA_PATH,
    UPDATE_CHANGES_PATH,
)
from job_application_agent.text_checks import check_update_texts, main

FIXTURES = Path(__file__).parent / "fixtures"


def item(value, file="Positions.csv"):
    return {"value": value, "source": {"file": file, "column": "Colonne"}}


@pytest.fixture
def profile():
    """The new archive: the fictional profile, plus one new experience."""
    data = json.loads((FIXTURES / "profile_data_fictif.json").read_text("utf-8"))
    new = copy.deepcopy(data["experiences"][0])
    new.update(
        id="autre-sa-2027-03",
        company=item("Autre SA"),
        title=item("Analytics Engineer"),
        location=item("Paris"),
        start=item("2027-03"),
        end=item(None),
        description=item("Création de 12 modèles dbt pour la finance."),
    )
    data["experiences"].insert(0, new)
    data["experiences"][1]["description"] = item("Tableaux de bord pour 5 équipes.")
    data["skills"].append(item("dbt", "Skills.csv"))
    return data


@pytest.fixture
def plan():
    return {
        "previous_archive_date": "2026-11-16",
        "archive_date": "2027-04-01",
        "new_experiences": ["autre-sa-2027-03"],
        "new_projects": [],
        "new_skills": ["dbt"],
        "suggestions": [
            {
                "section": "experiences",
                "id": "exemple-sa-2024-03",
                "before": "Tableaux de bord pour 3 équipes.",
                "after": "Tableaux de bord pour 5 équipes.",
            }
        ],
    }


def bullets(*texts):
    return [{"fr": text, "en": text} for text in texts]


@pytest.fixture
def ai():
    """Complete texts for the new entries and the suggestion."""
    return {
        "experiences": {
            "autre-sa-2027-03": {
                "title_en": "Analytics Engineer",
                "location_fr": "Paris",
                "location_en": "Paris",
                "bullets": bullets(
                    "Création de 12 modèles dbt",
                    "Modèles pour la finance",
                    "Industrialisation des modèles",
                ),
            }
        },
        "skills": [{"name": "dbt", "name_fr": "dbt", "name_en": "dbt"}],
        "suggestions": {
            "exemple-sa-2024-03": {
                "bullets": bullets(
                    "Tableaux de bord pour 5 équipes",
                    "Suivi des ventes",
                    "Reporting hebdomadaire",
                )
            }
        },
    }


def test_complete_texts_give_no_problem(profile, ai, plan):
    assert check_update_texts(profile, ai, plan) == []


def test_old_entries_and_main_texts_are_not_asked(profile, ai, plan):
    # No title, no strengths, no texts for the fictional profile's projects
    # and skills: they are already in the profile.
    problems = check_update_texts(profile, ai, plan)
    assert not any(p.where in ("suivi-des-ventes", "ai_texts.json") for p in problems)


def test_missing_texts_of_a_new_experience(profile, ai, plan):
    del ai["experiences"]["autre-sa-2027-03"]
    [problem] = check_update_texts(profile, ai, plan)
    assert (problem.where, problem.message) == ("autre-sa-2027-03", "texte manquant")


def test_missing_name_of_a_new_skill(profile, ai, plan):
    ai["skills"] = []
    [problem] = check_update_texts(profile, ai, plan)
    assert "« dbt » de l'archive oublié" in problem.message


def test_missing_suggestion(profile, ai, plan):
    del ai["suggestions"]
    [problem] = check_update_texts(profile, ai, plan)
    assert problem.where == "exemple-sa-2024-03 (suggestion)"


def test_one_suggested_point_is_enough(profile, ai, plan):
    # One added sentence gives one point: the others are already in the bank.
    ai["suggestions"]["exemple-sa-2024-03"]["bullets"] = bullets(
        "Tableaux de bord pour 5 équipes"
    )
    assert check_update_texts(profile, ai, plan) == []


def test_no_suggested_point(profile, ai, plan):
    ai["suggestions"]["exemple-sa-2024-03"]["bullets"] = []
    [problem] = check_update_texts(profile, ai, plan)
    assert problem.message == "0 points (attendu 1 à 8)"


def test_new_experience_still_needs_three_points(profile, ai, plan):
    ai["experiences"]["autre-sa-2027-03"]["bullets"] = bullets("Un seul point")
    [problem] = check_update_texts(profile, ai, plan)
    assert problem.message == "1 points (attendu 3 à 8)"


def test_invented_number_in_a_suggestion_is_an_alert(profile, ai, plan):
    ai["suggestions"]["exemple-sa-2024-03"]["bullets"][1]["fr"] = "Suivi de 40 KPI"
    ai["suggestions"]["exemple-sa-2024-03"]["bullets"][1]["en"] = "Tracked 40 KPIs"
    [problem] = check_update_texts(profile, ai, plan)
    assert problem.alert
    assert problem.where == "exemple-sa-2024-03 (suggestion)"


def test_suggestion_for_an_unchanged_entry_is_blocking(profile, ai, plan):
    ai["suggestions"]["autre-id"] = {"bullets": bullets("x")}
    [problem] = check_update_texts(profile, ai, plan)
    assert problem.blocking


def test_suggestions_of_the_wrong_type_are_blocking(profile, ai, plan):
    ai["suggestions"] = ["pas un objet"]
    [problem] = check_update_texts(profile, ai, plan)
    assert problem.blocking


def test_project_suggestion_is_a_summary(profile, ai, plan):
    plan["suggestions"] = [{"section": "projects", "id": "suivi-des-ventes"}]
    ai["suggestions"] = {
        "suivi-des-ventes": {"summary_fr": "Résumé.", "summary_en": ""}
    }
    problems = check_update_texts(profile, ai, plan)
    assert [(p.field, p.message) for p in problems] == [
        ("summary_en", "texte manquant")
    ]


def test_project_suggestion_short_in_one_language_only_is_fine(profile, ai, plan):
    plan["suggestions"] = [{"section": "projects", "id": "suivi-des-ventes"}]
    profile["projects"][0]["description"]["value"] = " ".join(["mot"] * 130)
    ai["suggestions"] = {
        "suivi-des-ventes": {
            "summary_fr": " ".join(["mot"] * 125),
            "summary_en": " ".join(["word"] * 118),
        }
    }
    assert check_update_texts(profile, ai, plan) == []


def test_main_with_update(tmp_path, monkeypatch, profile, ai, plan, capsys):
    monkeypatch.chdir(tmp_path)
    PROFILE_DATA_PATH.parent.mkdir(parents=True)
    PROFILE_DATA_PATH.write_text(json.dumps(profile), "utf-8")
    AI_TEXTS_PATH.write_text(json.dumps(ai), "utf-8")
    UPDATE_CHANGES_PATH.write_text(json.dumps(plan), "utf-8")
    assert main(["--update"]) == 0
    assert "aucun problème" in capsys.readouterr().out


def test_main_with_update_needs_the_changes_file(
    tmp_path, monkeypatch, profile, ai, capsys
):
    monkeypatch.chdir(tmp_path)
    PROFILE_DATA_PATH.parent.mkdir(parents=True)
    PROFILE_DATA_PATH.write_text(json.dumps(profile), "utf-8")
    AI_TEXTS_PATH.write_text(json.dumps(ai), "utf-8")
    assert main(["--update"]) == 1
    assert "update_changes.json" in capsys.readouterr().err
