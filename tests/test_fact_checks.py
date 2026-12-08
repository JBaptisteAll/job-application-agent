"""Tests for the fact checks of the AI texts (issue #25). Every text is fictional."""

import json
from pathlib import Path

import pytest

from job_application_agent.fact_checks import (
    check_facts,
    extract_numbers,
    invented_numbers,
    normalize_number,
    numbers_differ,
)

# --- Normalizing one number ------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("825000", "825000"),
        ("825 000", "825000"),
        ("825 000", "825000"),
        ("825 000", "825000"),
        ("825,000", "825000"),
        ("825.000", "825000"),
        ("1 234 567", "1234567"),
        ("1 234 567,89", "1234567.89"),
        ("1,234,567.89", "1234567.89"),
        ("1,5", "1.5"),
        ("1.5", "1.5"),
        ("1,50", "1.5"),
        ("2,0", "2"),
        ("007", "7"),
        ("0,75", "0.75"),
    ],
)
def test_normalize_number(raw, expected):
    assert normalize_number(raw) == expected


# --- Finding the numbers of a text -----------------------------------------------


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Plus de 825 000 lignes traitées", {"825000"}),
        ("825 000+ lignes", {"825000"}),
        ("Over 825,000 rows", {"825000"}),
        ("+30 % de temps gagné", {"30"}),
        ("30% faster", {"30"}),
        ("Note moyenne de 4,5 sur 5.", {"4.5", "5"}),
        ("En 2023, 120 clients suivis.", {"2023", "120"}),
        ("De 2019 à 2023", {"2019", "2023"}),
        ("2019-2023", {"2019", "2023"}),
        ("Python 3.13 et SQL", {"3.13"}),
        ("Stockage sur S3 et appels à GPT4 ou Python3", set()),
        ("Revenu moyen de 138 K€, soit €138K", {"138"}),
        ("Tous les jours à 4h, 10x plus vite", {"4", "10"}),
        ("825k lignes", {"825"}),
        ("Le 1er trimestre", {"1"}),
        ("1, 2 et 3 tableaux", {"1", "2", "3"}),
        ("Aucun chiffre ici.", set()),
        ("", set()),
        (None, set()),
    ],
)
def test_extract_numbers(text, expected):
    assert extract_numbers(text) == expected


# --- Comparing a text with its source --------------------------------------------


def test_reworded_number_is_not_invented():
    source = "Pipeline de 825 000+ lignes par jour pour Exemple SA."
    text = "Traitement quotidien de plus de 825 000 lignes."
    assert invented_numbers(text, source) == []


def test_number_written_another_way_is_not_invented():
    assert invented_numbers("Over 825,000 rows", "825 000 lignes") == []
    assert invented_numbers("Gain de 1.5 jour", "gain de 1,5 jour") == []


def test_invented_number_is_flagged():
    source = "Création de tableaux de bord pour l'équipe commerciale."
    text = "Création de 12 tableaux de bord, +40 % d'adoption."
    assert invented_numbers(text, source) == ["12", "40"]


def test_only_new_numbers_are_flagged():
    source = "Suivi de 3 indicateurs pour 50 magasins."
    text = "Suivi de 3 indicateurs pour 50 magasins, 200 utilisateurs."
    assert invented_numbers(text, source) == ["200"]


def test_missing_source_flags_every_number():
    assert invented_numbers("12 rapports en 2024", None) == ["12", "2024"]


def test_text_without_number_flags_nothing():
    assert invented_numbers(None, "825 000 lignes") == []


# --- Comparing a translation with its French version ------------------------------


def test_faithful_translation_keeps_every_number():
    french = "Plus de 825 000 lignes, +30 % de rapidité, note de 4,5."
    english = "Over 825,000 rows, 30% faster, 4.5 rating."
    assert numbers_differ(french, english) == ([], [])


def test_translation_that_loses_a_number_is_flagged():
    french = "12 tableaux de bord pour 3 équipes."
    english = "Dashboards for 3 teams."
    assert numbers_differ(french, english) == (["12"], [])


def test_translation_that_adds_a_number_is_flagged():
    french = "Tableaux de bord pour l'équipe."
    english = "5 dashboards for the team."
    assert numbers_differ(french, english) == ([], ["5"])


# --- Placeholders --------------------------------------------------------------------


def test_placeholders_are_not_numbers():
    text = "Gain de [CHIFFRE ?] heures pour [À COMPLÉTER]."
    assert extract_numbers(text) == set()


# --- Every text of ai_texts.json -----------------------------------------------------

FIXTURES = Path(__file__).parent / "fixtures"


def load(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


@pytest.fixture
def profile():
    data = load("profile_data_fictif.json")
    data["experiences"][0]["description"]["value"] = (
        "Tableaux de bord pour 3 équipes commerciales, suivi de 40 magasins."
    )
    return data


@pytest.fixture
def ai():
    return load("ai_texts_fictif.json")


def bullet(ai: dict, number: int) -> dict:
    return ai["experiences"]["exemple-sa-2024-03"]["bullets"][number - 1]


def test_faithful_fictional_texts_have_no_fact_problem(profile, ai):
    assert check_facts(profile, ai) == []


def test_bullet_may_use_the_dates_of_its_experience(profile, ai):
    bullet(ai, 1)["fr"] = "Chez Exemple SA depuis 2024, tableaux pour 3 équipes"
    bullet(ai, 1)["en"] = "At Exemple SA since 2024, dashboards for 3 teams"
    assert check_facts(profile, ai) == []


def test_invented_number_in_a_bullet_is_listed(profile, ai):
    bullet(ai, 2)["fr"] = "Suivi de 40 magasins et 12 rapports, 10x plus vite"
    bullet(ai, 2)["en"] = "Tracked 40 stores and 12 reports, 10x faster"
    assert check_facts(profile, ai) == [
        ("exemple-sa-2024-03", "b2 FR", "chiffres absents de l'archive : 10, 12"),
    ]


def test_translation_of_a_bullet_that_differs_is_listed(profile, ai):
    bullet(ai, 2)["fr"] = "Suivi de 40 magasins pour 3 équipes"
    bullet(ai, 2)["en"] = "Tracked 40 stores and 5 regions"
    assert check_facts(profile, ai) == [
        ("exemple-sa-2024-03", "b2 EN", "chiffres absents de la version FR : 5"),
        ("exemple-sa-2024-03", "b2 EN", "chiffres de la version FR absents : 3"),
    ]


def test_suffix_written_another_way_is_not_listed(profile, ai):
    bullet(ai, 2)["fr"] = "Suivi de 40 magasins, revenu moyen de 40 K€"
    bullet(ai, 2)["en"] = "Tracked 40 stores, average revenue of €40K"
    assert check_facts(profile, ai) == []


def test_invented_number_in_a_project_summary_is_listed(profile, ai):
    project = ai["projects"]["suivi-des-ventes"]
    project["summary_fr"] = "Tableau de bord Python et Power BI pour 25 régions."
    project["summary_en"] = "Python and Power BI dashboard for 25 regions."
    assert check_facts(profile, ai) == [
        ("suivi-des-ventes", "summary_fr", "chiffres absents de l'archive : 25"),
    ]


def test_names_are_not_checked(profile, ai):
    project = ai["projects"]["suivi-des-ventes"]
    project["summary_fr"] = "Tableau de bord Python et Kubernetes, au Japon."
    project["summary_en"] = "Python and Kubernetes dashboard, in Japan."
    assert check_facts(profile, ai) == []


def test_strengths_are_checked_against_the_whole_archive(profile, ai):
    ai["strengths_fr"] = "Diplômée en 2023, suivi de 40 magasins et 7 marques."
    ai["strengths_en"] = "Graduated in 2023, tracked 40 stores and 7 brands."
    assert check_facts(profile, ai) == [
        ("ai_texts.json", "strengths_fr", "chiffres absents de l'archive : 7"),
    ]
