"""Tests for the `check-texts` command. Every value comes from fictional fixtures."""

import copy
import json
from pathlib import Path

import pytest

from job_application_agent.paths import WORK
from job_application_agent.text_checks import (
    AI_TEXTS_PATH,
    PROFILE_DATA_PATH,
    check_texts,
    count_words,
    main,
)

FIXTURES = Path(__file__).parent / "fixtures"


def load(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def words(number: int) -> str:
    """A fictional text of exactly `number` words."""
    return " ".join(["mot"] * number)


@pytest.fixture
def profile():
    """The fictional profile, with a project text long enough for 120 words."""
    data = load("profile_data_fictif.json")
    data["projects"][0]["description"]["value"] = words(200)
    return data


@pytest.fixture
def ai():
    """The fictional AI texts, made valid: the summaries get 130 words."""
    texts = load("ai_texts_fictif.json")
    project = texts["projects"]["suivi-des-ventes"]
    project["summary_fr"] = words(130)
    project["summary_en"] = words(130)
    project["stack"] = ["Python", "power bi"]
    return texts


def messages(problems) -> list[str]:
    return [str(problem) for problem in problems]


# --- Words --------------------------------------------------------------------


@pytest.mark.parametrize(
    "text, expected",
    [
        ("L'équipe suit 12 indicateurs.", 4),
        ("Tableau-de-bord Power BI", 3),
        ("Cut reporting by [CHIFFRE ?] hours", 5),
        ("", 0),
    ],
)
def test_count_words(text, expected):
    assert count_words(text) == expected


# --- Valid texts --------------------------------------------------------------


def test_valid_texts_have_no_problem(profile, ai):
    assert check_texts(profile, ai) == []


def test_project_without_archive_text_expects_nothing(profile, ai):
    del ai["projects"]["analyse-rh"]
    assert check_texts(profile, ai) == []


def test_experience_without_archive_text_expects_nothing(profile, ai):
    profile["experiences"][0]["description"]["value"] = None
    ai["experiences"] = {}
    assert check_texts(profile, ai) == []


# --- Blocking problems --------------------------------------------------------


def test_unknown_identifier_is_blocking(profile, ai):
    ai["projects"]["projet-invente"] = copy.deepcopy(ai["projects"]["suivi-des-ventes"])
    problems = check_texts(profile, ai)
    assert [p.blocking for p in problems] == [True]
    assert "projet-invente" in messages(problems)[0]


@pytest.mark.parametrize(
    "change, field",
    [
        (lambda ai: ai.update(skills="SQL"), "skills"),
        (lambda ai: ai.update(title_fr=["Data Analyst"]), "title_fr"),
        (
            lambda ai: ai["experiences"]["exemple-sa-2024-03"].update(
                bullets="un point"
            ),
            "bullets",
        ),
        (
            lambda ai: ai["experiences"]["exemple-sa-2024-03"]["bullets"].append(
                "un point"
            ),
            "b4",
        ),
        (lambda ai: ai["projects"]["suivi-des-ventes"].update(stack="Python"), "stack"),
        (
            lambda ai: ai["projects"]["suivi-des-ventes"].update(summary_en=130),
            "summary_en",
        ),
    ],
)
def test_wrong_type_is_blocking(profile, ai, change, field):
    change(ai)
    problems = check_texts(profile, ai)
    assert problems and all(p.blocking for p in problems)
    assert any(p.field == field for p in problems)


# --- Problems to review -------------------------------------------------------


@pytest.mark.parametrize("count", [2, 9])
def test_bullet_count_outside_3_to_8(profile, ai, count):
    bullet = {"fr": "Un point", "en": "A point"}
    ai["experiences"]["exemple-sa-2024-03"]["bullets"] = [bullet] * count
    assert messages(check_texts(profile, ai)) == [
        f"- exemple-sa-2024-03 · bullets : {count} points (attendu 3 à 8)"
    ]


@pytest.mark.parametrize("count", [119, 151])
def test_summary_outside_120_to_150_words(profile, ai, count):
    ai["projects"]["suivi-des-ventes"]["summary_en"] = words(count)
    assert messages(check_texts(profile, ai)) == [
        f"- suivi-des-ventes · summary_en : {count} mots (attendu 120 à 150)"
    ]


@pytest.mark.parametrize("count", [60, 151])
def test_short_archive_text_allows_a_short_summary_only(profile, ai, count):
    profile["projects"][0]["description"]["value"] = words(80)
    ai["projects"]["suivi-des-ventes"]["summary_en"] = words(count)
    expected = (
        []
        if count == 60
        else ["- suivi-des-ventes · summary_en : 151 mots (attendu 120 à 150)"]
    )
    assert messages(check_texts(profile, ai)) == expected


@pytest.mark.parametrize("count", [120, 150])
def test_summary_limits_are_included(profile, ai, count):
    ai["projects"]["suivi-des-ventes"]["summary_fr"] = words(count)
    assert check_texts(profile, ai) == []


def test_missing_texts_are_listed(profile, ai):
    del ai["strengths_en"]
    ai["experiences"]["exemple-sa-2024-03"]["bullets"][0]["en"] = " "
    ai["projects"]["suivi-des-ventes"]["summary_fr"] = None
    assert messages(check_texts(profile, ai)) == [
        "- ai_texts.json · strengths_en : texte manquant",
        "- exemple-sa-2024-03 · b1 EN : texte manquant",
        "- suivi-des-ventes · summary_fr : texte manquant",
    ]


def test_forgotten_entry_is_listed(profile, ai):
    del ai["experiences"]["exemple-sa-2024-03"]
    assert messages(check_texts(profile, ai)) == [
        "- exemple-sa-2024-03 · experiences : texte manquant"
    ]


def test_skill_absent_from_the_archive(profile, ai):
    ai["skills"].append(
        {"name": "Kubernetes", "name_fr": "Kubernetes", "name_en": "Kubernetes"}
    )
    assert messages(check_texts(profile, ai)) == [
        "- skills[10] · name : « Kubernetes » absent de l'archive, ignoré"
    ]


def test_forgotten_archive_skill(profile, ai):
    ai["skills"] = [s for s in ai["skills"] if s["name"] != "Git"]
    assert messages(check_texts(profile, ai)) == [
        "- skills · name : « Git » de l'archive oublié"
    ]


def test_empty_stack_is_not_flagged(profile, ai):
    ai["projects"]["suivi-des-ventes"]["stack"] = []
    assert check_texts(profile, ai) == []


def test_stack_accepts_a_merged_archive_name(profile, ai):
    ai["projects"]["suivi-des-ventes"]["stack"].append("Microsoft Power BI")
    assert check_texts(profile, ai) == []


def test_stack_tool_outside_the_profile(profile, ai):
    ai["projects"]["suivi-des-ventes"]["stack"].append("Kubernetes")
    assert messages(check_texts(profile, ai)) == [
        "- suivi-des-ventes · stack : « Kubernetes » n'est pas une compétence du profil, retiré"
    ]


# --- Command ------------------------------------------------------------------


@pytest.fixture
def in_tmp(tmp_path, monkeypatch, profile, ai):
    """Run from an empty folder with the two fictional work files."""
    monkeypatch.chdir(tmp_path)
    (tmp_path / WORK).mkdir(parents=True)

    def write(texts: dict) -> None:
        (tmp_path / AI_TEXTS_PATH).write_text(json.dumps(texts), encoding="utf-8")

    (tmp_path / PROFILE_DATA_PATH).write_text(json.dumps(profile), encoding="utf-8")
    write(ai)
    return write


def test_main_without_problem(in_tmp, capsys):
    assert main([]) == 0
    assert "aucun problème" in capsys.readouterr().out


def test_main_asks_once_then_lets_final_pass(in_tmp, ai, capsys):
    ai["projects"]["suivi-des-ventes"]["summary_en"] = words(100)
    in_tmp(ai)
    assert main([]) == 1
    assert "Textes à reprendre (une seule fois)" in capsys.readouterr().err
    assert main(["--final"]) == 0
    assert "100 mots" in capsys.readouterr().out


def test_main_final_still_stops_on_blocking(in_tmp, ai, capsys):
    ai["experiences"]["experience-inventee"] = {}
    in_tmp(ai)
    assert main(["--final"]) == 1
    assert "Bloquant" in capsys.readouterr().err


def test_main_never_changes_the_texts(in_tmp, ai, tmp_path):
    ai["projects"]["suivi-des-ventes"]["summary_en"] = words(100)
    in_tmp(ai)
    before = (tmp_path / AI_TEXTS_PATH).read_text(encoding="utf-8")
    main(["--final"])
    assert (tmp_path / AI_TEXTS_PATH).read_text(encoding="utf-8") == before


@pytest.mark.parametrize("content", [None, "pas du JSON", "[1, 2]"])
def test_main_unreadable_texts_are_blocking(in_tmp, tmp_path, capsys, content):
    if content is None:
        (tmp_path / AI_TEXTS_PATH).unlink()
    else:
        (tmp_path / AI_TEXTS_PATH).write_text(content, encoding="utf-8")
    assert main(["--final"]) == 1
    assert "Bloquant" in capsys.readouterr().err


def test_main_lists_number_alerts_without_asking_the_ai(in_tmp, ai, capsys):
    bullet = ai["experiences"]["exemple-sa-2024-03"]["bullets"][0]
    bullet["fr"] = "Conception de 12 tableaux de bord"
    bullet["en"] = "Designed 12 dashboards"
    in_tmp(ai)
    assert main([]) == 0
    out = capsys.readouterr().out
    assert "Chiffres à vérifier à la relecture" in out
    assert "exemple-sa-2024-03 · b1 FR : chiffres absents de l'archive : 12" in out


def test_main_asks_the_ai_only_for_the_texts_to_review(in_tmp, ai, capsys):
    ai["projects"]["suivi-des-ventes"]["summary_en"] = words(100)
    bullet = ai["experiences"]["exemple-sa-2024-03"]["bullets"][0]
    bullet["fr"] = "Conception de 12 tableaux de bord"
    bullet["en"] = "Designed 12 dashboards"
    in_tmp(ai)
    assert main([]) == 1
    err = capsys.readouterr().err
    assert "100 mots" in err
    assert "chiffres absents" not in err
    assert main(["--final"]) == 0
    out = capsys.readouterr().out
    assert "100 mots" in out
    assert "chiffres absents de l'archive : 12" in out
