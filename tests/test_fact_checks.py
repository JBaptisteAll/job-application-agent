"""Tests for the fact checks of the AI texts (issue #25). Every text is fictional."""

import pytest

from job_application_agent.fact_checks import (
    extract_numbers,
    invented_names,
    invented_numbers,
    name_candidates,
    names_differ,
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


# --- Finding the words shaped like a name -----------------------------------------


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Pipeline Airflow et PySpark sur S3.", ["Airflow", "PySpark", "S3"]),
        ("Appel à GPT-4 depuis Node.js.", ["GPT-4", "Node.js"]),
        ("Code en C++ et C#, données sous PostgreSQL.", ["C++", "C#", "PostgreSQL"]),
        ("Mission pour L'Exemple à Exempleville.", ["Exemple", "Exempleville"]),
        ("Développement d'un ETL d'Airflow.", ["ETL", "Airflow"]),
        ("PySpark en début de phrase.", ["PySpark"]),
        ("Python en début de phrase.", []),
        ("Premier point.\nAirflow en début de ligne.", []),
        ("Fin de phrase. Airflow ensuite.", []),
        ("Modèles avec scikit-learn et dbt.", []),
        ("Airflow, Airflow et encore Airflow", ["Airflow"]),
        ("Tableaux pour Exemple SA, puis Exemple SA.", ["Exemple", "SA"]),
        ("", []),
        (None, []),
    ],
)
def test_name_candidates(text, expected):
    assert name_candidates(text) == expected


# --- Comparing the names of a text with its source -----------------------------------


def test_invented_tool_and_client_are_flagged():
    source = "Collecte de données web et nettoyage pour une agence."
    text = "Collecte web avec Scrapy et nettoyage pour Exemple SA."
    assert invented_names(text, source) == ["Scrapy", "Exemple", "SA"]


def test_name_of_the_source_passes_with_any_case():
    source = "Orchestration des flux avec airflow et stockage s3."
    text = "Orchestration des flux sous Airflow, stockage sur S3."
    assert invented_names(text, source) == []


def test_name_of_the_profile_skills_passes():
    source = "Traitement de gros volumes de données."
    text = "Traitement distribué de gros volumes avec PySpark."
    assert invented_names(text, source, known=["PySpark", "Power BI"]) == []


def test_skill_of_several_words_passes():
    text = "Tableaux de bord sous Power BI."
    assert invented_names(text, "Tableaux de bord.", known=["Power BI"]) == []


def test_generic_words_never_need_a_source():
    text = "Suivi des KPI et du ROI, réunions en English chaque March."
    assert invented_names(text, "Suivi de l'activité.") == []


def test_tools_are_not_generic_words():
    assert invented_names("Requêtes SQL et flux ETL.", "Requêtes.") == ["SQL", "ETL"]


# --- Comparing the names of a translation with its French version --------------------


def test_faithful_translation_keeps_every_name():
    french = "Airflow orchestre les flux de Exemple SA sur S3."
    english = "Orchestrated Exemple SA flows on S3 with Airflow."
    assert names_differ(french, english) == ([], [])


def test_translation_that_loses_a_client_is_flagged():
    french = "Tableaux Power BI pour Exemple SA."
    english = "Power BI dashboards."
    assert names_differ(french, english) == (["Exemple", "SA"], [])


def test_translation_that_adds_a_tool_is_flagged():
    french = "Nettoyage des données collectées."
    english = "Cleaned the collected data with Pandas."
    assert names_differ(french, english) == ([], ["Pandas"])
