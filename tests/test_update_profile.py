"""Tests for `update-profil` and `--apply` (issue #24). Every value is fictional."""

import difflib
import json
from pathlib import Path

import pytest
from test_init_profile import make_archive

from job_application_agent.archive import read_archive
from job_application_agent.init_profile import save_profile_data
from job_application_agent.paths import (
    ARCHIVE_CONTACT_PATH,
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
    # The AI reads the report: the email is named, never written (#103).
    place = ARCHIVE_CONTACT_PATH.as_posix()
    assert f"- Email : modifié sur LinkedIn. Nouvelle valeur dans {place}." in manual
    assert "@example.com" not in report()
    assert "c.martin@example.com" in ARCHIVE_CONTACT_PATH.read_text(encoding="utf-8")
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
    assert "« Visible : non »" in missing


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


# --- `--apply` ---------------------------------------------------------------

FIXTURES = Path(__file__).parent / "fixtures"
NEW_AI_TEXTS = {
    "experiences": {
        "autre-sa-2027-03": {
            "title_en": "Analytics Engineer",
            "location_fr": "Paris",
            "location_en": "Paris",
            "bullets": [{"fr": "Création de modèles dbt", "en": "Built dbt models"}],
        }
    },
    "projects": {},
    "skills": [{"name": "dbt", "name_fr": "dbt", "name_en": "dbt"}],
    "suggestions": {
        "exemple-sa-2024-03": {
            "bullets": [
                {
                    "fr": "Tableaux de bord pour 5 équipes",
                    "en": "Dashboards for 5 teams",
                }
            ]
        }
    },
}


@pytest.fixture
def written(tmp_path, monkeypatch):
    """A real profile written from the previous archive, reviewed and edited."""
    from job_application_agent.paths import AI_TEXTS_PATH, ANSWERS_PATH
    from job_application_agent.write_profile import main as write_profile

    monkeypatch.chdir(tmp_path)
    previous = make_archive(tmp_path / "ancienne" / PREVIOUS_NAME, PREVIOUS_FILES)
    data = build_profile_data(read_archive(previous), "2026-11-16")
    save_profile_data(data, PROFILE_DATA_PATH)
    ANSWERS_PATH.write_text(
        (FIXTURES / "onboarding_answers_fictif.json").read_text("utf-8"), "utf-8"
    )
    assert write_profile([]) == 0
    AI_TEXTS_PATH.unlink(missing_ok=True)
    # The user reviews and corrects the three files.
    for path in (PROFIL_PATH, EXPERIENCES_PATH, PROJECTS_PATH):
        text = path.read_text("utf-8").replace("reviewed: false", "reviewed: true")
        path.write_text(text.replace("[INCOMPLETE]", "ma correction"), "utf-8")
    make_archive(ARCHIVE_FOLDER / NEW_NAME, NEW_FILES)
    assert main([]) == 0
    AI_TEXTS_PATH.write_text(json.dumps(NEW_AI_TEXTS, ensure_ascii=False), "utf-8")
    return {
        path: path.read_text("utf-8")
        for path in (PROFIL_PATH, EXPERIENCES_PATH, PROJECTS_PATH)
    }


FRONT_MATTER_KEYS = ("archive_date:", "reviewed:")
EMPTY_LINES = {
    "N/A",
    "Aucune expérience dans l'archive.",
    "Aucun projet dans l'archive.",
}


def only_insertions(old: str, new: str) -> list[str]:
    """The old lines that `--apply` removed or changed, when it should not have.

    Allowed: inserting lines anywhere, changing `archive_date` and `reviewed`,
    and replacing a line that only says there is nothing yet.
    """
    matcher = difflib.SequenceMatcher(
        a=old.split("\n"), b=new.split("\n"), autojunk=False
    )
    wrong = []
    for tag, start, end, _, _ in matcher.get_opcodes():
        if tag in ("replace", "delete"):
            wrong += [
                line
                for line in matcher.a[start:end]
                if not line.startswith(FRONT_MATTER_KEYS) and line not in EMPTY_LINES
            ]
    return wrong


def test_apply_keeps_every_existing_line_in_order(written):
    assert main(["--apply"]) == 0
    for path, before in written.items():
        assert only_insertions(before, path.read_text("utf-8")) == [], path


def test_apply_adds_the_new_experience_first(written):
    assert main(["--apply"]) == 0
    text = EXPERIENCES_PATH.read_text("utf-8")
    assert text.index("### autre-sa-2027-03 : Autre SA") < text.index(
        "### exemple-sa-2024-03 : Exemple SA"
    )
    assert "- `b1` FR : Création de modèles dbt" in text


def test_apply_adds_skill_and_certification_rows(written):
    assert main(["--apply"]) == 0
    text = PROFIL_PATH.read_text("utf-8")
    assert "| dbt | dbt | non <!-- src: linkedin, Skills.csv --> |" in text
    assert "| Azure Fundamentals | Microsoft | 2027-02 | N/A" in text


def test_apply_updates_the_front_matter(written):
    assert main(["--apply"]) == 0
    for path in (PROFIL_PATH, EXPERIENCES_PATH):
        text = path.read_text("utf-8")
        assert "archive_date: 2027-04-01" in text and "reviewed: false" in text
    # No project was added: the user's review still stands.
    projects = PROJECTS_PATH.read_text("utf-8")
    assert "archive_date: 2027-04-01" in projects and "reviewed: true" in projects


def test_apply_reads_a_file_saved_with_an_invisible_mark(written):
    # Some editors on Windows add it (BOM): the front matter was not updated.
    PROFIL_PATH.write_text(PROFIL_PATH.read_text("utf-8"), "utf-8-sig")
    assert main(["--apply"]) == 0
    text = PROFIL_PATH.read_text("utf-8")
    assert text.startswith("---\n")
    assert "archive_date: 2027-04-01" in text and "reviewed: false" in text


def test_apply_replaces_the_snapshot(written):
    assert main(["--apply"]) == 0
    snapshot = json.loads(SNAPSHOT_PATH.read_text("utf-8"))
    assert snapshot["archive_date"] == "2027-04-01"


def test_apply_completes_the_report(written):
    assert main(["--apply"]) == 0
    text = report()
    assert "## ✅ Ajouté automatiquement" in text
    assert "Suggestions de points, à copier si elles te plaisent :" in text
    assert "  - FR : Tableaux de bord pour 5 équipes" in text
    assert "    EN : Dashboards for 5 teams" in text


def test_second_update_with_the_same_archive_reports_nothing(written, capsys):
    assert main(["--apply"]) == 0
    assert main([]) == 0
    assert "déjà à jour" in capsys.readouterr().out


def test_renamed_section_is_listed_not_inserted(written):
    text = written[PROFIL_PATH].replace("## 6. Compétences", "## Mes compétences")
    PROFIL_PATH.write_text(text, "utf-8")
    assert main(["--apply"]) == 0
    assert "| dbt | dbt |" not in PROFIL_PATH.read_text("utf-8")
    assert "## ⚠️ Pas pu être ajouté automatiquement" in report()
    assert "- Compétence : dbt" in report()


def test_apply_without_update_files_stops(written, capsys):
    UPDATE_CHANGES_PATH.unlink()
    assert main(["--apply"]) == 1
    assert "Lance d'abord" in capsys.readouterr().err
    assert all(path.read_text("utf-8") == text for path, text in written.items())


def test_apply_with_files_of_another_run_stops(written, capsys):
    data = json.loads(PROFILE_DATA_PATH.read_text("utf-8"))
    data["archive_date"] = "2027-05-01"
    PROFILE_DATA_PATH.write_text(json.dumps(data), "utf-8")
    assert main(["--apply"]) == 1
    assert "ne correspondent pas" in capsys.readouterr().err
    assert all(path.read_text("utf-8") == text for path, text in written.items())


def test_removed_description_asks_no_suggestion(in_tmp):
    positions = (
        "Company Name,Title,Description,Location,Started On,Finished On\n"
        "Exemple SA,Data Analyst,,Lyon,Mar 2024,\n"
    )
    (ARCHIVE_FOLDER / NEW_NAME).unlink()
    make_archive(
        ARCHIVE_FOLDER / NEW_NAME, {**PREVIOUS_FILES, "Positions.csv": positions}
    )
    assert main([]) == 0
    changes = json.loads(UPDATE_CHANGES_PATH.read_text(encoding="utf-8"))
    assert changes["suggestions"] == []
    assert "Description modifiée sur LinkedIn" in report()


# --- Skills found in the new entries (issue #75) -----------------------------


def find_pyspark(text: str, found_in: list[str]) -> None:
    """The new experience names PySpark, and the AI lists it as found."""
    data = json.loads(PROFILE_DATA_PATH.read_text("utf-8"))
    for item in data["experiences"]:
        if item["id"] == "autre-sa-2027-03":
            item["description"]["value"] = text
    PROFILE_DATA_PATH.write_text(json.dumps(data, ensure_ascii=False), "utf-8")
    from job_application_agent.paths import AI_TEXTS_PATH

    ai = {
        **NEW_AI_TEXTS,
        "found_skills": [
            {
                "name": "PySpark",
                "name_fr": "PySpark",
                "name_en": "PySpark",
                "found_in": found_in,
            }
        ],
    }
    AI_TEXTS_PATH.write_text(json.dumps(ai, ensure_ascii=False), "utf-8")


FOUND_ROW = (
    "| PySpark | PySpark | non <!-- src: ai, trouvée dans autre-sa-2027-03 --> |"
)


def test_apply_adds_a_skill_found_in_a_new_entry(written, capsys):
    find_pyspark("Modèles dbt et calculs PySpark", ["autre-sa-2027-03"])
    assert main(["--apply"]) == 0
    text = PROFIL_PATH.read_text("utf-8")
    assert FOUND_ROW in text
    assert text.index("| dbt | dbt |") < text.index(FOUND_ROW)
    assert only_insertions(written[PROFIL_PATH], text) == []
    assert "Compétences trouvées dans les textes : PySpark" in report()
    assert "trouvée(s) dans les textes et ajoutée(s) : PySpark" in (
        capsys.readouterr().out
    )


def test_apply_ignores_a_skill_found_in_an_old_entry(written):
    find_pyspark("Modèles dbt", ["exemple-sa-2024-03"])
    assert main(["--apply"]) == 0
    assert "PySpark" not in PROFIL_PATH.read_text("utf-8")
    assert "Compétences trouvées" not in report()


def test_apply_never_adds_a_skill_already_in_the_table(written):
    text = written[PROFIL_PATH].replace(
        "| Python |", "| pyspark | PySpark | oui <!-- src: user --> |\n| Python |", 1
    )
    PROFIL_PATH.write_text(text, "utf-8")
    find_pyspark("Modèles dbt et calculs PySpark", ["autre-sa-2027-03"])
    assert main(["--apply"]) == 0
    assert PROFIL_PATH.read_text("utf-8").count("PySpark") == 1


def test_found_skill_is_listed_when_the_section_was_renamed(written):
    text = written[PROFIL_PATH].replace("## 6. Compétences", "## Mes compétences")
    PROFIL_PATH.write_text(text, "utf-8")
    find_pyspark("Modèles dbt et calculs PySpark", ["autre-sa-2027-03"])
    assert main(["--apply"]) == 0
    assert "- Compétence : PySpark" in report()


# --- Skills that the user already had (issue #139) ---------------------------


@pytest.mark.parametrize(
    ("row", "name_en"),
    [
        ("| DBT | DBT |", "dbt"),
        ("| Modèles de données | Data models |", "Data model"),
        ("| Modèles de données | N/A |", "dbt"),
    ],
    ids=["capital letters", "plural, in English", "other language"],
)
def test_a_skill_written_by_the_user_is_never_added_twice(
    written, capsys, row, name_en
):
    from job_application_agent.paths import AI_TEXTS_PATH

    before = written[PROFIL_PATH].replace(
        "| Python |", f"{row} oui <!-- src: user --> |\n| Python |", 1
    )
    PROFIL_PATH.write_text(before, "utf-8")
    names = {"name": "dbt", "name_fr": "Modèle de données", "name_en": name_en}
    ai = {**NEW_AI_TEXTS, "skills": [names]}
    AI_TEXTS_PATH.write_text(json.dumps(ai, ensure_ascii=False), "utf-8")
    assert main(["--apply"]) == 0
    text = PROFIL_PATH.read_text("utf-8")
    assert row in text
    assert text.count("Skills.csv -->") == before.count("Skills.csv -->")
    assert "## ℹ️ Déjà dans tes compétences (rien n'a été ajouté)\n\n- dbt\n" in report()
    assert "- Compétences : dbt" not in report()
    # The new position and the certification.
    assert "2 entrée(s) ajoutée(s)" in capsys.readouterr().out
