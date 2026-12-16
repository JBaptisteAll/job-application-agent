"""Tests for the identifiers of experiences and projects."""

import pytest

from job_application_agent.identifiers import (
    experience_id,
    file_part,
    main_title,
    make_unique,
    project_id,
    shorten,
    slugify,
)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Exemple SA", "exemple-sa"),
        ("Café & Co.", "cafe-co"),
        ("Société Générale", "societe-generale"),
        ("  Data -- Lab  ", "data-lab"),
        ("📊 Suivi des ventes 🚀", "suivi-des-ventes"),
        ("L'Oréal", "l-oreal"),
        ("ÉCOLE 42", "ecole-42"),
        ("🚀", ""),
        ("", ""),
        (None, ""),
    ],
)
def test_slugify(text, expected):
    assert slugify(text) == expected


def test_identifiers_use_only_allowed_characters():
    assert set(slugify("Ünïcödé — Ça marche ! (v2.0)")) <= set(
        "abcdefghijklmnopqrstuvwxyz0123456789-"
    )


@pytest.mark.parametrize(
    ("company", "start", "expected"),
    [
        ("Exemple SA", "2024-03", "exemple-sa-2024-03"),
        ("Exemple SA", "2024", "exemple-sa-2024"),
        ("Exemple SA", None, "exemple-sa"),
        (None, "2024-03", "experience-2024-03"),
        (None, None, "experience"),
    ],
)
def test_experience_id(company, start, expected):
    assert experience_id(company, start) == expected


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Suivi des ventes", "suivi-des-ventes"),
        ("Behind the Stream: Analyzing a Catalogue", "behind-the-stream"),
        ("Flight Tracker | dbt project", "flight-tracker"),
        ("Hotel Pipeline – Architecture médaillon", "hotel-pipeline"),
        ("Hotel Pipeline — Architecture médaillon", "hotel-pipeline"),
        ("Hotel Pipeline - Architecture médaillon", "hotel-pipeline"),
        ("E-commerce Data Lakehouse", "e-commerce-data-lakehouse"),
        (
            "Turning Weather Data into Actionable Insights for Weekend Getaways",
            "turning-weather-data-into-actionable",
        ),
        ("🚀", "projet"),
        (None, "projet"),
    ],
)
def test_project_id(name, expected):
    assert project_id(name) == expected


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Behind the Stream: Analyzing", "Behind the Stream"),
        ("Pipeline de données Ventes – ETL", "Pipeline de données Ventes"),
        ("E-commerce Data Lakehouse", "E-commerce Data Lakehouse"),
        (": Starts with a separator", ": Starts with a separator"),
        ("🚀 : Rocket project", "🚀 : Rocket project"),
        ("", ""),
        (None, ""),
    ],
)
def test_main_title(name, expected):
    assert main_title(name) == expected


@pytest.mark.parametrize(
    ("identifier", "expected"),
    [
        ("short-one", "short-one"),
        ("a" * 40, "a" * 40),
        (
            "turning-weather-data-into-actionable-insights",
            "turning-weather-data-into-actionable",
        ),
        (
            "exactly-forty-characters-long-identifier-x",
            "exactly-forty-characters-long-identifier",
        ),
        ("b" * 45, "b" * 40),
    ],
)
def test_shorten_cuts_between_words(identifier, expected):
    assert shorten(identifier) == expected
    assert len(shorten(identifier)) <= 40


def test_project_ids_never_end_with_a_hyphen():
    assert not project_id("A very long project title that goes on - and on").endswith(
        "-"
    )


def test_shortened_project_ids_stay_unique():
    names = ["Sales Dashboard: version A", "Sales Dashboard: version B"]
    assert make_unique([project_id(name) for name in names]) == [
        "sales-dashboard",
        "sales-dashboard-2",
    ]


def test_make_unique_numbers_repeated_identifiers():
    assert make_unique(["a", "b", "a", "a"]) == ["a", "b", "a-2", "a-3"]


def test_make_unique_skips_a_number_already_taken():
    assert make_unique(["a-2", "a", "a"]) == ["a-2", "a", "a-3"]


def test_make_unique_keeps_unique_identifiers():
    assert make_unique(["a", "b"]) == ["a", "b"]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Data Analyst - Pricing & Revenue", "Data_Analyst_Pricing_Revenue"),
        ("Léa Müller-Dupont", "Lea_Muller_Dupont"),
        ("Data Engineer " * 5, "Data_Engineer_Data_Engineer_Data_Engineer_Data"),
        ("🚀", ""),
        (None, ""),
    ],
)
def test_a_file_name_keeps_only_simple_letters(text, expected):
    assert file_part(text) == expected
