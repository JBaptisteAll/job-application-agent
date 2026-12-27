"""Tests for the years and degrees compared with their quotes (issue #99)."""

import unicodedata

import pytest

from job_application_agent.offer_proofs import (
    asked_years,
    bac_levels,
    degree_problem,
    experience_asked,
    salary_given,
    years_problem,
)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("3 à 5 ans d'expérience", [3]),
        ("3-5 years", [3]),
        ("entre 3 et 5 ans", [3]),
        ("3 ans à 5 ans", [3]),
        ("3+ years of relevant experience", [3]),
        ("Minimum 5 ans", [5]),
        ("0 à 2 ans", [0]),
        ("Au moins trois ans", [3]),
        ("trois (3) ans", [3]),
        ("Two years", [2]),
        ("5 ans en data, dont 2 ans en management", [5, 2]),
        ("depuis plus de 110 ans", []),
        ("Bac+5", []),
        ("Une première expérience", []),
        ("CDI", []),
    ],
)
def test_the_years_asked_are_read(text, expected):
    assert asked_years(text) == expected
    # An offer may hold the letter and its accent as two characters.
    assert asked_years(unicodedata.normalize("NFD", text)) == expected


@pytest.mark.parametrize(
    ("years", "quote"),
    [
        (3, "3 à 5 ans d'expérience"),
        (2.0, "deux ans d'expérience"),
        (2, "5 ans en data, dont 2 ans en management"),
        (None, "3 à 5 ans d'expérience"),
        # Not understood, but the number is there.
        (3, "3 belles années"),
        # Not compared: months, and a maximum.
        (2, "24 mois d'expérience"),
        (0, "moins de 3 ans d'expérience"),
    ],
)
def test_years_that_the_quote_proves_or_may_prove(years, quote):
    assert years_problem(years, quote) is None


@pytest.mark.parametrize(
    ("years", "quote", "message"),
    [
        (1, "3 à 5 ans d'expérience", "demande 3 an(s), pas 1"),
        (5, "3 à 5 ans d'expérience", "demande 3 an(s), pas 5"),
        (3, "Une expérience significative", "aucun nombre d'années, écris null"),
        # Read as 1 year, then as nothing: the same offer got two scores.
        (1, "Une expérience préalable en data", "aucun nombre d'années, écris null"),
    ],
)
def test_years_that_the_quote_contradicts(years, quote, message):
    assert message in years_problem(years, quote)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Bac+5", {"5"}),
        ("de formation BAC + 3/5", {"3", "5"}),
        ("Bac +3 à Bac +5", {"3", "5"}),
        ("Bac+5 ou 3 ans d'expérience", {"5"}),
        ("Master en informatique", set()),
    ],
)
def test_the_levels_are_read(text, expected):
    assert bac_levels(text) == expected


def test_a_degree_is_compared_with_its_quote():
    assert degree_problem("Bac+5", "De formation Bac+3/5") is None
    # Nothing to compare: the level is given by a word.
    assert degree_problem("Bac+5", "Master exigé") is None
    assert degree_problem("Master", "Bac+5 exigé") is None
    assert "demande Bac+3, pas Bac+5" in degree_problem("Bac+5", "Bac+3 exigé")


@pytest.mark.parametrize(
    ("offer", "expected"),
    [
        ("Vous avez 3 à 5 ans d’expérience en data.", "3 à 5 ans d’expérience"),
        ("3+ years of relevant experience", "3+ years of relevant experience"),
        ("Expérience de minimum 5 ans", "Expérience de minimum 5 ans"),
        ("Expérience : 2 ans", "Expérience : 2 ans"),
        # The age of the company is not a requirement.
        ("Depuis 10 ans, nous offrons une expérience unique.", None),
        ("Une équipe créée il y a 10 ans\nExpérience en data", None),
        ("Une première expérience", None),
    ],
)
def test_the_experience_asked_is_found_in_the_offer(offer, expected):
    assert experience_asked(offer) == expected


@pytest.mark.parametrize(
    ("offer", "expected"),
    [
        ("CDI\nSalaire : 40 000 € brut", "Salaire : 40 000 €"),
        ("Rémunération : 38-42 k€ selon profil", "Rémunération : 38-42 k€"),
        ("Salary: €45k per year", "Salary: €45k"),
        ("45K € par an, package complet", "45K €"),
        # Neither an amount alone nor a word alone is a salary.
        ("Un chiffre d'affaires de 3 000 000 €", None),
        ("Rémunération attractive", None),
        ("Un salaire versé sur 13 mois", None),
    ],
)
def test_the_salary_is_found_in_the_offer(offer, expected):
    assert salary_given(offer) == expected
