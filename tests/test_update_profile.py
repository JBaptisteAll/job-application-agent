"""Tests for `update-profil`, first step (issue #24). Every value is fictional."""

import json
from pathlib import Path

import pytest
from test_init_profile import make_archive

from job_application_agent.archive import read_archive
from job_application_agent.paths import (
    ARCHIVE_FOLDER,
    EXPERIENCES_PATH,
    PROFIL_PATH,
    PROFILE_DATA_PATH,
    PROJECTS_PATH,
    SNAPSHOT_PATH,
    UPDATE_CHANGES_PATH,
    UPDATE_REPORT_PATH,
)
from job_application_agent.profile_data import build_profile_data
from job_application_agent.update_profile import main

PREVIOUS_NAME = "Complete_LinkedInDataExport_11-16-2026.zip"
NEW_NAME = "Complete_LinkedInDataExport_04-01-2027.zip"

PREVIOUS_FILES = {
    "Profile.csv": (
        "First Name,Last Name,Headline,Summary,Geo Location,Websites\n"
        "Camille,Martin,Data Analyst,Résumé.,Lyon,\n"
    ),
    "Email Addresses.csv": (
        "Email Address,Confirmed,Primary,Updated On\n"
        "camille.martin@example.com,Yes,Yes,1/1/26\n"
    ),
    "Positions.csv": (
        "Company Name,Title,Description,Location,Started On,Finished On\n"
        "Exemple SA,Data Analyst,Tableaux de bord pour 3 équipes,Lyon,Mar 2024,\n"
    ),
    "Projects.csv": (
        "Title,Description,Url,Started On,Finished On\n"
        "Suivi des ventes,Tableau de bord des ventes,,Jan 2025,Feb 2025\n"
    ),
    "Skills.csv": "Name\nSQL\nPython\n",
    "Languages.csv": "Name,Proficiency\nFrançais,Native or bilingual proficiency\n",
}

NEW_FILES = {
    **PREVIOUS_FILES,
    "Email Addresses.csv": (
        "Email Address,Confirmed,Primary,Updated On\n"
        "c.martin@example.com,Yes,Yes,3/1/27\n"
    ),
    "Positions.csv": (
        "Company Name,Title,Description,Location,Started On,Finished On\n"
        "Autre SA,Analytics Engineer,Modèles dbt,Paris,Mar 2027,\n"
        "Exemple SA,Data Analyst,Tableaux de bord pour 5 équipes,Lyon,Mar 2024,Feb 2027\n"
    ),
    "Projects.csv": "Title,Description,Url,Started On,Finished On\n",
    "Skills.csv": "Name\nsql\nPython\ndbt\n",
    "Certifications.csv": (
        "Name,Url,Authority,Started On,Finished On,License Number\n"
        "Azure Fundamentals,,Microsoft,Feb 2027,,\n"
    ),
    "Languages.csv": (
        "Name,Proficiency\n"
        "Français,Native or bilingual proficiency\n"
        "Espagnol,Limited working proficiency\n"
    ),
}


@pytest.fixture
def in_tmp(tmp_path, monkeypatch):
    """A profile written from the previous archive, and the new archive dropped."""
    monkeypatch.chdir(tmp_path)
    previous = make_archive(tmp_path / "ancienne" / PREVIOUS_NAME, PREVIOUS_FILES)
    snapshot = build_profile_data(read_archive(previous), "2026-11-16")
    SNAPSHOT_PATH.parent.mkdir(parents=True, exist_ok=True)
    SNAPSHOT_PATH.write_text(json.dumps(snapshot, ensure_ascii=False), "utf-8")
    for path in (PROFIL_PATH, EXPERIENCES_PATH, PROJECTS_PATH):
        path.write_text("mes corrections", encoding="utf-8")
    make_archive(ARCHIVE_FOLDER / NEW_NAME, NEW_FILES)
    return tmp_path


def report() -> str:
    return UPDATE_REPORT_PATH.read_text(encoding="utf-8")


def test_profile_files_are_never_changed(in_tmp):
    assert main([]) == 0
    for path in (PROFIL_PATH, EXPERIENCES_PATH, PROJECTS_PATH):
        assert path.read_text(encoding="utf-8") == "mes corrections"


def test_snapshot_is_not_replaced_before_apply(in_tmp):
    before = SNAPSHOT_PATH.read_text(encoding="utf-8")
    assert main([]) == 0
    assert SNAPSHOT_PATH.read_text(encoding="utf-8") == before


def test_new_profile_data_is_written_for_check_texts(in_tmp):
    assert main([]) == 0
    data = json.loads(PROFILE_DATA_PATH.read_text(encoding="utf-8"))
    assert data["archive_date"] == "2027-04-01"
    assert [item["id"] for item in data["experiences"]] == [
        "autre-sa-2027-03",
        "exemple-sa-2024-03",
    ]


def test_changes_for_the_ai(in_tmp):
    assert main([]) == 0
    changes = json.loads(UPDATE_CHANGES_PATH.read_text(encoding="utf-8"))
    assert changes["previous_archive_date"] == "2026-11-16"
    assert changes["archive_date"] == "2027-04-01"
    assert changes["new_experiences"] == ["autre-sa-2027-03"]
    assert changes["new_projects"] == []
    assert changes["new_skills"] == ["dbt"]
    [suggestion] = changes["suggestions"]
    assert suggestion["id"] == "exemple-sa-2024-03"
    assert suggestion["before"] == "Tableaux de bord pour 3 équipes"
    assert suggestion["after"] == "Tableaux de bord pour 5 équipes"


def test_report_groups_what_is_added(in_tmp):
    assert main([]) == 0
    text = report()
    assert text.startswith(
        "# Mise à jour du profil : archive du 2027-04-01 (précédente : 2026-11-16)"
    )
    added = text.split("## ✅")[1].split("## ")[0]
    assert "Expérience : Autre SA, Analytics Engineer (2027-03 → présent)" in added
    assert "Certification : Azure Fundamentals — Microsoft (2027-02)" in added
    assert "Compétences : dbt (mise en avant : non" in added


def test_report_lists_what_to_report_by_hand(in_tmp):
    assert main([]) == 0
    manual = report().split("## ✏️")[1].split("## 🗑️")[0]
    assert "- Email : camille.martin@example.com → c.martin@example.com" in manual
    assert "- exemple-sa-2024-03, Fin : présent → 2027-02" in manual
    assert "Description modifiée sur LinkedIn" in manual
    assert "  > Tableaux de bord pour 3 équipes" in manual
    assert "  > Tableaux de bord pour 5 équipes" in manual
    assert "Nouvelle entrée, à ajouter : Langue : Espagnol" in manual
    assert manual.index("### 1. Identité") < manual.index("### 4. Expériences")


def test_report_lists_missing_entries_without_deleting(in_tmp):
    assert main([]) == 0
    missing = report().split("## 🗑️")[1]
    assert "Projet : suivi-des-ventes" in missing
    assert "« Afficher : non »" in missing


def test_case_of_a_skill_is_not_reported(in_tmp):
    assert main([]) == 0
    assert "SQL" not in report() and "sql" not in report()


def test_summary_line(in_tmp, capsys):
    assert main([]) == 0
    out = capsys.readouterr().out
    assert "nouveauté(s)" in out and "update_report.md" in out


def test_no_snapshot_stops_without_changing_anything(in_tmp, capsys):
    SNAPSHOT_PATH.unlink()
    assert main([]) == 1
    assert "Copie de l'archive introuvable" in capsys.readouterr().err
    assert not PROFILE_DATA_PATH.exists()
    assert not UPDATE_REPORT_PATH.exists()


def test_unreadable_snapshot(in_tmp, capsys):
    SNAPSHOT_PATH.write_text("pas du json", encoding="utf-8")
    assert main([]) == 1
    assert "illisible" in capsys.readouterr().err


def test_same_archive_is_already_up_to_date(in_tmp, capsys):
    (ARCHIVE_FOLDER / NEW_NAME).unlink()
    make_archive(ARCHIVE_FOLDER / PREVIOUS_NAME, PREVIOUS_FILES)
    assert main([]) == 0
    assert "déjà à jour" in capsys.readouterr().out
    assert not UPDATE_REPORT_PATH.exists()


def test_older_archive_stops(in_tmp, capsys):
    (ARCHIVE_FOLDER / NEW_NAME).unlink()
    make_archive(
        ARCHIVE_FOLDER / "Complete_LinkedInDataExport_08-30-2026.zip", PREVIOUS_FILES
    )
    assert main([]) == 1
    assert "plus ancienne" in capsys.readouterr().err


def test_newer_archive_without_changes(in_tmp, capsys):
    (ARCHIVE_FOLDER / NEW_NAME).unlink()
    make_archive(ARCHIVE_FOLDER / NEW_NAME, PREVIOUS_FILES)
    assert main([]) == 0
    assert "Rien n'a changé" in capsys.readouterr().out
    assert "Rien n'a changé" in report()


def test_no_archive(in_tmp, capsys):
    (ARCHIVE_FOLDER / NEW_NAME).unlink()
    assert main([]) == 1
    assert "Aucune archive trouvée" in capsys.readouterr().err


def test_archive_given_as_argument(in_tmp):
    other = make_archive(Path("ailleurs") / NEW_NAME, NEW_FILES)
    assert main([str(other)]) == 0
    assert UPDATE_REPORT_PATH.exists()
