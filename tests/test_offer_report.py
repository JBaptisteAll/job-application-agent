"""Tests for the full analysis of an offer (issue #101). All data is fictional."""

import copy
import json
from datetime import date
from pathlib import Path

import pytest
from test_offer_analysis import FACTS, FOLDER, PROFILE, set_day, work, write

from job_application_agent import offer_analysis
from job_application_agent.offer_analysis import main, main_decide
from job_application_agent.offer_report import (
    NOTES_TITLE,
    best_examples,
    build_evidence,
    entry_names,
    offered,
    places_text,
    positions,
    render_report,
    to_prepare,
)
from job_application_agent.paths import OFFER_FACTS_PATH, OFFER_PATH, PROFILE_PATH
from job_application_agent.scoring import load_grid

__all__ = ["work"]  # The fixture of the other file: three work files.

REPORT = FOLDER / "analyse.md"


def analysis() -> dict:
    return json.loads((FOLDER / "analysis.json").read_text(encoding="utf-8"))


def section(title: str, text: str | None = None) -> str:
    """The text of one part of the report."""
    text = REPORT.read_text(encoding="utf-8") if text is None else text
    assert f"\n## {title}\n" in text, title
    return text.split(f"\n## {title}\n")[1].split("\n## ")[0].strip()


def titles(text: str) -> list[str]:
    return [line[3:] for line in text.splitlines() if line.startswith("## ")]


def change(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def experience(id_: str, **values) -> dict:
    return {"id": id_, "company": None, "start": None, "end": None} | values


# --- The names ----------------------------------------------------------------


def test_an_entry_is_shown_by_its_name():
    profile = {
        "experiences": [
            experience("a", company="Exemple SA", job_title_fr="Data Analyst"),
            experience("b", company="Autre", job_title_fr="Stagiaire"),
            experience("c", company="Autre", job_title_fr="Analyste"),
            experience("d", company="Double", job_title_fr="Vente", start="2019-05"),
            experience("e", company="Double", job_title_fr="Vente", start="2021-05"),
            experience("f", job_title_fr="Indépendant"),
            experience("g"),
        ],
        "projects": [
            {"id": "h", "name_fr": "ClimAdvisor : fiabilité des prévisions"},
            {"id": "i", "name_fr": None, "name_en": "Sales Tracker"},
            {"id": "j"},
        ],
    }
    assert entry_names(profile) == {
        "a": "Exemple SA",
        "b": "Autre, Stagiaire",
        "c": "Autre, Analyste",
        "d": "Double, Vente (2019)",
        "e": "Double, Vente (2021)",
        "f": "Indépendant",
        "g": "g",
        "h": "ClimAdvisor",
        "i": "Sales Tracker",
        "j": "j",
    }


@pytest.mark.parametrize(
    ("names", "expected"),
    [
        (["SQL"], "SQL"),
        (["Looker", "Tableau"], "Looker ou Tableau"),
        (["AWS", "GCP", "Azure"], "AWS, GCP ou Azure"),
    ],
)
def test_a_choice_is_easy_to_read(names, expected):
    assert offered(names) == expected


# --- What the profile proves --------------------------------------------------


@pytest.fixture
def evidence():
    """Python in three places, dbt in a project, Excel nowhere, Spark missing."""
    profile = copy.deepcopy(PROFILE)
    names = ["Python", "dbt", "Excel"]
    profile["skills"] = [{"skill_fr": name, "skill_en": name} for name in names]
    profile["experiences"] = [
        experience("old", company="Ancienne", end="2020-01", full_text="Python"),
        experience("now", company="Exemple", end="présent", full_text="Python"),
    ]
    profile["experiences"].append(experience("other", company="Hôtel", end="2019"))
    profile["projects"] = [
        {"id": "p", "name_fr": "Ventes", "end": "2025-03", "stack": ["Python", "dbt"]},
        {"id": "q", "name_fr": "Météo", "end": "2024-03", "stack": ["Python"]},
    ]
    facts = copy.deepcopy(FACTS)
    facts["experience"]["matching"] = ["now"]
    facts["skills"] = [
        {"names": ["Excel"], "level": "plus", "profile_skill": "Excel"},
        {"names": ["Python"], "level": "required", "profile_skill": "Python"},
        {"names": ["dbt"], "level": "recommended", "profile_skill": "dbt"},
        {"names": ["Spark"], "level": "required", "profile_skill": None},
    ]
    return build_evidence(facts, profile, load_grid(), date(2026, 12, 15))


def test_each_skill_says_where_it_was_used(evidence):
    shown = {
        skill["names"][0]: (skill["proof"], places_text(skill))
        for skill in evidence["skills"]
    }
    assert shown == {
        # A position before a project, the most recent first.
        "Python": (
            "experience",
            "Exemple (en cours), Ancienne (2020), projet Ventes (2025), et 1 autre",
        ),
        "dbt": ("project", "projet Ventes (2025)"),
        "Excel": ("listed", "nulle part : à prouver"),
        "Spark": (None, "–"),
    }


def test_the_examples_cover_the_skills_asked(evidence):
    # The project covers Python and dbt: nothing is left for the positions.
    assert best_examples(evidence["skills"]) == [
        "**projet Ventes (2025)** : Python, dbt"
    ]
    assert best_examples([]) == []


def test_the_positions_that_count_are_shown(evidence):
    # « Hôtel » is not in the field asked, and shows no skill asked.
    assert positions(evidence) == [
        "**Exemple** (date inconnue – présent) : Python",
        "**Ancienne** (date inconnue – 01/2020) : Python",
    ]
    evidence["skills"] = []
    assert positions(evidence) == ["**Exemple** (date inconnue – présent)"]


def test_the_missing_skills_share_one_advice(evidence):
    (spark,) = [skill for skill in evidence["skills"] if skill["names"] == ["Spark"]]
    analysis = {"gaps": []}
    assert to_prepare(analysis, evidence)[0].startswith(
        "**Spark** (requise), absente de ton profil"
    )
    assert "comment tu comptes l'apprendre." in to_prepare(analysis, evidence)[0]
    evidence["skills"].append(spark | {"names": ["Java", "Scala"]})
    advice = to_prepare(analysis, evidence)[0]
    assert advice.startswith("**Spark** et **Java ou Scala** (requises), absentes de")
    assert advice.endswith("comment tu comptes les apprendre.")


# --- The report ---------------------------------------------------------------


def test_the_report_is_complete(work, capsys):
    assert main([]) == 0
    text = REPORT.read_text(encoding="utf-8")
    assert titles(text) == [
        "Ta décision",
        "En bref",
        "Ce que demande l'offre",
        "Les compétences demandées",
        "Ton expérience pour ce poste",
        "Tes exemples les plus utiles",
        "Tes points forts",
        "Les écarts",
        "À préparer avant l'entretien",
        "À demander au recruteur",
        "Alertes",
        "Le détail de la note",
        "Mes notes",
    ]
    assert text.startswith("# Data Analyst\n")
    assert "- **Entreprise** : Exemple SA\n" in text
    assert "- **Analysée le** : 15 décembre 2026\n" in text
    assert "[ouvrir l'annonce](https://example.com/offre)" in text
    assert section("Ta décision") == "Pas encore prise."
    assert "Expérience en data : 2 ans" in section("En bref")
    assert "| SQL | requise | SQL | Exemple (2026) |" in section(
        "Les compétences demandées"
    )
    assert "| Lieu | Lille | hors zone | « CDI à Lille » |" in section(
        "Ce que demande l'offre"
    )
    assert "Suivi de 12 magasins (Suivi des ventes)" in section("Tes points forts")
    assert "**dbt** (fortement recommandée), absente de ton profil" in section(
        "À préparer avant l'entretien"
    )
    assert "L'annonce ne précise pas le télétravail." in section(
        "À demander au recruteur"
    )
    assert "Grille de notation : version 2." in section("Le détail de la note")
    # The screen and the report never show an identifier.
    assert "suivi-des-ventes" not in text + capsys.readouterr().out


def test_the_salary_is_shown_or_asked(work):
    main([])
    question = "L'annonce ne précise pas le salaire."
    assert question in section("À demander au recruteur")
    assert "| Salaire | non précisé | – | – |" in section("Ce que demande l'offre")
    facts = copy.deepcopy(FACTS)
    facts["quotes"]["salary"] = "Salaire : 40 à 45 k€"
    write(OFFER_FACTS_PATH, facts)
    change(OFFER_PATH, "SQL", "Salaire : 40 à 45 k€. SQL")
    assert main(["--again"]) == 0
    assert question not in REPORT.read_text(encoding="utf-8")
    assert "Salaire annoncé : « Salaire : 40 à 45 k€ »" in section("En bref")


def test_a_salary_not_kept_by_the_ai_is_an_alert(work):
    change(OFFER_PATH, "SQL", "Salaire : 40 k€. SQL")
    main([])
    assert "l'analyse ne garde aucun salaire" in section("Alertes")


@pytest.mark.parametrize(
    ("degree", "expected"),
    [
        ({"reached": True}, "niveau atteint"),
        ({"equivalence": True}, "équivalence acceptée"),
        ({}, "niveau non atteint"),
    ],
)
def test_the_degree_held_is_shown(work, degree, expected):
    profile = copy.deepcopy(PROFILE)
    profile["education"] = [{"degree": "Licence"}, {"degree": None}]
    write(PROFILE_PATH, profile)
    facts = copy.deepcopy(FACTS)
    facts["degree"] |= degree
    write(OFFER_FACTS_PATH, facts)
    main([])
    row = f"| Diplôme | Bac+5 | {expected} : Licence | « Bac+5 exigé » |"
    assert row in section("Ce que demande l'offre")


def test_the_contract_wanted_is_shown_when_the_offer_names_none(work):
    facts = copy.deepcopy(FACTS)
    facts["contracts"], facts["quotes"]["contracts"] = [], None
    write(OFFER_FACTS_PATH, facts)
    main([])
    row = "| Contrat | non précisé | tu cherches : CDI | – |"
    assert row in section("Ce que demande l'offre")


def test_the_analysis_keeps_what_the_coach_needs(work):
    main([])
    skills = analysis()["evidence"]["skills"]
    assert [(skill["names"], skill["proof"]) for skill in skills] == [
        (["SQL"], "experience"),
        (["dbt"], None),
    ]
    assert skills[0]["places"][0]["id"] == "exemple-2025-01"
    assert analysis()["report"]["file"] == "analyse.md"


def test_the_decision_is_added(work):
    main([])
    assert main_decide([str(FOLDER), "discard", "--reason", "location"]) == 0
    assert section("Ta décision") == "**Écarter** (hors zone), le 15 décembre 2026."
    assert main_decide([str(FOLDER), "apply"]) == 0
    assert section("Ta décision") == "**Postuler**, le 15 décembre 2026."
    assert [path.name for path in FOLDER.glob("*.md")] == ["analyse.md"]


def test_an_offer_that_stops_has_a_short_report(work):
    facts = copy.deepcopy(FACTS)
    facts["stop"] = "internal_only"
    facts["quotes"]["stop"] = "SQL exigé"
    write(OFFER_FACTS_PATH, facts)
    assert main([]) == 0
    text = REPORT.read_text(encoding="utf-8")
    assert "réservée" in section("Analyse arrêtée")
    assert "Le détail de la note" not in titles(text)
    assert "Ce que demande l'offre" not in titles(text)


def test_a_bar_never_breaks_a_table(work):
    facts = copy.deepcopy(FACTS)
    facts["skills"][1]["names"] = ["dbt | cloud"]
    write(OFFER_FACTS_PATH, facts)
    change(OFFER_PATH, "dbt recommandé", "dbt | cloud recommandé")
    assert main([]) == 0
    assert "| dbt \\| cloud | fortement" in section("Les compétences demandées")


def test_an_analysis_made_before_has_a_report_too(work):
    """Neither the evidence nor the name of the entries, and the first grid."""
    main([])
    former = analysis()
    for key in ("evidence", "report"):
        del former[key]
    del former["strengths"][0]["name"]
    for key in ("unproven", "outside", "grid_version"):
        del former["score"][key]
    former["score"]["components"].append(
        {
            "key": "contract",
            "points": 10,
            "maximum": 10,
            "reason": "CDI",
            "malus": 0,
        }
    )
    write(FOLDER / "analysis.json", former)
    REPORT.unlink()
    assert main_decide([str(FOLDER), "apply"]) == 0
    assert "| Contrat | 10/10 | CDI |" in section("Le détail de la note")
    assert "(suivi-des-ventes)" in section("Tes points forts")
    assert "Les compétences demandées" not in titles(REPORT.read_text("utf-8"))


# --- The notes of the user ----------------------------------------------------


def test_the_notes_are_kept_in_the_same_file(work, monkeypatch):
    main([])
    text = REPORT.read_text(encoding="utf-8").split(NOTES_TITLE)[0]
    # Some editors remove the spaces at the end of the file.
    write(REPORT, f"{text}{NOTES_TITLE}\n\nVoir **Alex**.\n\n### Salaire\n\nÀ dire.")
    set_day(monkeypatch, 16)
    assert main([]) == 0
    assert main_decide([str(FOLDER), "apply"]) == 0
    assert section("Ta décision") == "**Postuler**, le 16 décembre 2026."
    notes = REPORT.read_text(encoding="utf-8").split(NOTES_TITLE)[1]
    assert notes.strip() == "Voir **Alex**.\n\n### Salaire\n\nÀ dire."
    assert [path.name for path in FOLDER.glob("*.md")] == ["analyse.md"]


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("# Data Analyst", "# Le poste de mes rêves"),
        # Without the title, nothing tells the notes from the report.
        (NOTES_TITLE, "## Autre chose"),
    ],
)
def test_a_changed_report_is_never_replaced(work, old, new):
    main([])
    change(REPORT, "<!--", "Voir Alex. <!--")
    change(REPORT, old, new)
    before = REPORT.read_text(encoding="utf-8")
    assert main_decide([str(FOLDER), "apply"]) == 0
    assert REPORT.read_text(encoding="utf-8") == before
    second = (FOLDER / "analyse_v2.md").read_text(encoding="utf-8")
    assert section("Ta décision", second).startswith("**Postuler**")
    assert ("Voir Alex." in second) is (old != NOTES_TITLE)
    # The next change goes to the second file.
    assert main_decide([str(FOLDER), "discard"]) == 0
    assert "Écarter" in (FOLDER / "analyse_v2.md").read_text(encoding="utf-8")
    assert len(list(FOLDER.glob("*.md"))) == 2


def test_a_file_of_the_user_with_this_name_is_never_replaced(work):
    main([])
    former = analysis()
    del former["report"]
    write(FOLDER / "analysis.json", former)
    write(REPORT, "Mon fichier")
    assert main_decide([str(FOLDER), "apply"]) == 0
    assert REPORT.read_text(encoding="utf-8") == "Mon fichier"
    assert (FOLDER / "analyse_v2.md").is_file()


def test_a_report_deleted_is_written_again(work):
    main([])
    REPORT.unlink()
    assert main_decide([str(FOLDER), "apply"]) == 0
    assert REPORT.is_file()


def test_a_report_that_cannot_be_written_stops_nothing(work, monkeypatch, capsys):
    def refused(*_):
        raise PermissionError("accès refusé")

    monkeypatch.setattr(offer_analysis, "save_report", refused)
    assert main([]) == 0
    captured = capsys.readouterr()
    assert "Analyse complète non mise à jour : accès refusé" in captured.err
    assert "à relire avant un entretien" not in captured.out
    assert main_decide([str(FOLDER), "apply"]) == 0
    assert analysis()["decision"]["choice"] == "apply"


def test_the_same_analysis_gives_the_same_report(work):
    main([])
    text = render_report(analysis())
    assert REPORT.read_text(encoding="utf-8").startswith(text)
    # The profile can change later: the report does not read it.
    PROFILE_PATH.unlink()
    assert main_decide([str(FOLDER), "apply"]) == 0
