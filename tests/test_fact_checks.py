"""Tests for the fact checks of the AI texts (issue #25). Every text is fictional."""

import pytest

from job_application_agent.fact_checks import (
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
        ("Stockage sur S3 et appels à GPT4", set()),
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
