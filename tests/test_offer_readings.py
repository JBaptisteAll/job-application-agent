"""Tests for `offer-readings` (issue #32). Every offer is fictional."""

import json
import shutil
from datetime import date
from pathlib import Path

import pytest

from job_application_agent import offer_readings
from job_application_agent.offer_analysis import AnalysisError
from job_application_agent.offer_facts import QUOTES, check_offer_facts
from job_application_agent.offer_readings import (
    READINGS,
    SETS,
    Offer,
    compare_skills,
    load_expected,
    load_offers,
    main,
    reading_path,
)
from job_application_agent.paths import EVALUATION_RESULTS_FOLDER, OFFER_NAME

ROOT = Path(__file__).parents[1]
PUBLIC = SETS["public"]
TODAY = date(2026, 12, 25)
REPORT = EVALUATION_RESULTS_FOLDER / "public_2026-12-25.md"


@pytest.fixture
def folder(tmp_path, monkeypatch):
    """An empty repository that holds the fictional set only."""
    shutil.copytree(ROOT / "evaluation", tmp_path / "evaluation")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(offer_readings, "today_here", lambda: TODAY)
    return tmp_path


def perfect_facts(offer: Offer) -> dict:
    """What a perfect reading would write for this offer."""
    known = {
        name.casefold(): name
        for name in ("SQL", "Python", "Power BI", "dbt", "Docker", "Snowflake", "Excel")
    }
    return {
        "title": "Poste",
        "company": None,
        "url": None,
        "language": "fr",
        "stop": None,
        "location": None,
        "zone": None,
        "remote": None,
        "skills": [
            {
                "names": skill["names"],
                "level": skill["level"],
                "profile_skill": known.get(skill["names"][0].casefold()),
            }
            for skill in offer.skills
        ],
        "experience": {
            "years": None,
            "junior_accepted": False,
            "field": None,
            "matching": [],
        },
        "business": {
            "level": "none",
            "experience": None,
            "reason": None,
            "quote": None,
        },
        "languages": [],
        "context": {"target_role": True, "ambition": False, "career_change": False},
        "contracts": [],
        "degree": {"required": None, "equivalence": False, "reached": False},
        "not_wanted": [],
        "contradictions": [],
        "message_to_ai": None,
        "strengths": [],
        "quotes": dict.fromkeys(QUOTES),
    }


def write_readings(change=None) -> None:
    """Three perfect readings of each offer. `change` edits the facts of one."""
    for offer in load_offers(PUBLIC):
        for number in range(1, READINGS + 1):
            facts = perfect_facts(offer)
            if change:
                change(offer.name, number, facts)
            path = reading_path(PUBLIC, offer.name, number)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(facts), encoding="utf-8")


def offer_with(*skills, tolerated=()) -> Offer:
    listed = [{"names": names, "level": level} for names, level in skills]
    return Offer("test", "", listed, list(tolerated))


def read(*skills) -> list[dict]:
    return [{"names": names, "level": level} for names, level in skills]


# --- The fictional set --------------------------------------------------------


def test_the_fictional_set_is_complete_and_can_be_read(folder):
    offers = load_offers(PUBLIC)
    assert [offer.name for offer in offers] == [
        "analytics-engineer",
        "data-analyst",
        "data-engineer",
    ]
    profile = json.loads(PUBLIC.profile.read_text(encoding="utf-8"))
    for offer in offers:
        assert check_offer_facts(perfect_facts(offer), profile, offer.text) == []


# --- One reading --------------------------------------------------------------


def test_a_perfect_reading_has_no_mistake():
    offer = offer_with((["SQL"], "required"), (["Excel"], "plus"))
    result = compare_skills(offer, read((["excel"], "plus"), (["SQL"], "required")))
    assert (result.right, result.total, result.mistakes) == (2, 2, [])


def test_a_forgotten_an_added_and_a_wrong_level_are_mistakes():
    offer = offer_with((["SQL"], "required"), (["dbt"], "plus"), (["Git"], "plus"))
    result = compare_skills(
        offer,
        read((["SQL"], "required"), (["dbt"], "required"), (["Hadoop"], "plus")),
    )
    assert (result.right, result.total) == (1, 4)
    assert result.mistakes == [
        "dbt : « requise » au lieu de « un plus »",
        "Git : oubliée",
        "Hadoop : en trop",
    ]


def test_a_choice_read_as_two_skills_is_a_mistake():
    offer = offer_with((["Snowflake", "BigQuery"], "required"))
    result = compare_skills(
        offer, read((["Snowflake"], "required"), (["BigQuery"], "required"))
    )
    assert (result.right, result.total) == (1, 2)
    assert result.mistakes == ["BigQuery : en trop"]


def test_two_skills_read_as_a_choice_are_a_mistake():
    offer = offer_with((["CI/CD"], "required"), (["Docker"], "required"))
    result = compare_skills(offer, read((["CI/CD", "Docker"], "required")))
    assert (result.right, result.mistakes) == (1, ["Docker : oubliée"])


def test_a_close_name_is_the_same_skill():
    offer = offer_with((["Data Science/ML"], "plus"))
    assert compare_skills(offer, read((["ML"], "plus"))).right == 1


def test_the_exact_name_is_paired_before_a_close_one():
    offer = offer_with((["Power BI"], "plus"), (["BI"], "required"))
    result = compare_skills(offer, read((["BI"], "required"), (["Power BI"], "plus")))
    assert (result.right, result.mistakes) == (2, [])


def test_a_tolerated_name_never_counts():
    offer = offer_with((["SQL"], "required"), tolerated=["logging", "alerting"])
    skills = [(["SQL"], "required"), (["logging", "alerting"], "plus")]
    assert compare_skills(offer, read(*skills)).total == 1
    skills[1] = (["logging", "Hadoop"], "plus")
    assert compare_skills(offer, read(*skills)).total == 2


# --- The answers of the human -------------------------------------------------


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("skills = [", "mal écrit"),
        ("tolerated = []", "au moins un bloc"),
        ("skils = []", "clé inconnue « skils »"),
        ('[[skills]]\nnames = ["SQL"]', "« names » et « level »"),
        ('[[skills]]\nnames = ["SQL"]\nlevel = "must"', "niveau inconnu « must »"),
        ('[[skills]]\nnames = []\nlevel = "plus"', "au moins un nom"),
        ('[[skills]]\nnames = "SQL"\nlevel = "plus"', "liste de noms attendue"),
        ('[[skills]]\nnames = ["dbt"]\nlevel = "plus"', "« dbt » absent"),
    ],
)
def test_a_mistake_in_the_answers_is_explained(tmp_path, text, message):
    path = tmp_path / "expected.toml"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(AnalysisError, match=message):
        load_expected(path, "SQL exigé")


# --- The commands -------------------------------------------------------------


def test_prepare_lists_each_reading_and_removes_the_former_ones(folder, capsys):
    write_readings()
    assert main(["prepare", "public"]) == 0
    shown = capsys.readouterr().out
    assert "Profil : evaluation/profile.json" in shown
    for offer in load_offers(PUBLIC):
        for number in range(1, READINGS + 1):
            path = reading_path(PUBLIC, offer.name, number)
            assert (
                f"evaluation/offers/{offer.name}/{OFFER_NAME} | {path.as_posix()}"
                in (shown)
            )
            assert path.parent.is_dir()
            assert not path.exists()


def test_perfect_readings_reach_both_targets(folder, capsys):
    write_readings()
    assert main(["compare", "public"]) == 0
    shown = capsys.readouterr().out
    assert "| analytics-engineer | 24 sur 24 |" in shown
    assert "bien lues : atteint (69 sur 69, soit 10.0 sur 10)" in shown
    assert "d'écart par offre : atteint" in shown
    assert "en trop" not in shown
    assert f"Rapport : {REPORT.as_posix()}" in shown


def test_a_reading_that_differs_is_shown_with_its_effect(folder, capsys):
    def change(name, number, facts):
        if name == "analytics-engineer" and number == 2:
            facts["skills"].append(
                {"names": ["Hadoop"], "level": "required", "profile_skill": None}
            )
            facts["skills"][0]["profile_skill"] = None

    write_readings(change)
    assert main(["compare", "public"]) == 0
    shown = capsys.readouterr().out
    assert "| analytics-engineer | 24 sur 25 | de " in shown
    assert "non atteint (analytics-engineer)" in shown
    assert "- Hadoop : en trop (1 lecture sur 3)" in shown
    assert "lien avec le profil pour SQL : SQL ; aucun ; SQL" in shown


def test_other_facts_that_change_the_score_are_shown(folder, capsys):
    def change(name, number, facts):
        if name == "analytics-engineer" and number == 3:
            facts["experience"]["years"] = 3
            facts["quotes"]["experience"] = "3 ans d'expérience"

    write_readings(change)
    main(["compare", "public"])
    assert "années demandées : aucune ; aucune ; 3" in capsys.readouterr().out


def test_a_fact_without_effect_on_the_score_is_not_shown(folder, capsys):
    def change(name, number, facts):
        if name == "analytics-engineer" and number == 3:
            facts["experience"]["field"] = "data"
            facts["experience"]["matching"] = ["exemple-distribution-2024-01"]

    write_readings(change)
    main(["compare", "public"])
    assert "expériences qui comptent" not in capsys.readouterr().out


def test_a_refused_or_missing_reading_never_reaches_the_target(folder, capsys):
    def change(name, number, facts):
        if name == "data-analyst" and number == 1:
            facts["skills"][0]["names"] = ["Kafka"]

    write_readings(change)
    missing = reading_path(PUBLIC, "data-engineer", 2)
    missing.unlink()
    assert main(["compare", "public"]) == 0
    shown = capsys.readouterr().out
    assert "non atteint (data-analyst, data-engineer)" in shown
    assert "2 lecture(s) manquante(s) ou refusée(s)" in shown
    assert "« Kafka » absent de l'offre" in shown
    assert f"- `{missing.as_posix()}`" in shown


def test_check_lists_the_facts_to_correct_without_a_report(folder, capsys):
    write_readings()
    assert main(["check", "public"]) == 0
    assert "Toutes les lectures sont utilisables." in capsys.readouterr().out

    broken = reading_path(PUBLIC, "data-analyst", 1)
    facts = json.loads(broken.read_text(encoding="utf-8"))
    facts["skills"][0]["names"] = ["Kafka"]
    broken.write_text(json.dumps(facts), encoding="utf-8")
    assert main(["check", "public"]) == 1
    shown = capsys.readouterr().err
    assert "Lectures à corriger" in shown
    assert f"- `{broken.as_posix()}`" in shown
    assert "« Kafka » absent de l'offre" in shown
    assert not REPORT.exists()


def test_each_report_is_kept(folder):
    write_readings()
    main(["compare", "public"])
    main(["compare", "public"])
    assert REPORT.is_file()
    assert REPORT.with_name("public_2026-12-25_2.md").is_file()


def test_the_private_set_is_explained_when_it_is_empty(folder, capsys):
    assert main(["compare", "private"]) == 1
    shown = capsys.readouterr().err
    assert "Aucune offre dans user_data/evaluation/offers/" in shown
