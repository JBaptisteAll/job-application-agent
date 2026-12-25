"""Tests for the `init-profil` entry point. No real archive is ever used."""

import json
import zipfile
from pathlib import Path

import pytest

from job_application_agent.init_profile import (
    OUTPUT_PATH,
    QUESTIONS_PATH,
    InitError,
    check_archive,
    find_latest_archive,
    main,
)
from job_application_agent.paths import ARCHIVE_CONTACT_PATH, ARCHIVE_FOLDER

FICTIONAL_FILES = {
    "Profile.csv": (
        "First Name,Last Name,Headline,Summary,Geo Location,Websites\n"
        "Camille,Martin,Data Analyst,,Lyon,\n"
    ),
    "Positions.csv": (
        "Company Name,Title,Description,Location,Started On,Finished On\n"
        "Exemple SA,Data Analyst,Tableaux de bord,Lyon,Mar 2024,\n"
    ),
    "Skills.csv": "Name\nSQL\nPython\n",
}


def make_archive(path: Path, files: dict[str, str] = FICTIONAL_FILES) -> Path:
    """Build a fictional export .zip at `path`."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as archive:
        for name, content in files.items():
            archive.writestr(name, content.encode("utf-8-sig"))
    return path


@pytest.fixture
def in_tmp(tmp_path, monkeypatch):
    """Run each test from an empty folder, like a fresh clone."""
    monkeypatch.chdir(tmp_path)
    return tmp_path


# --- Finding the archive ----------------------------------------------------


def test_find_latest_archive_uses_the_date_in_the_name(in_tmp):
    folder = in_tmp / "linkedin_export"
    make_archive(folder / "Complete_LinkedInDataExport_08-30-2026.zip")
    latest = make_archive(folder / "Complete_LinkedInDataExport_11-16-2026.zip")
    make_archive(folder / "sans_date.zip")
    assert find_latest_archive(folder) == latest


def test_find_latest_archive_looks_in_subfolders(in_tmp):
    folder = in_tmp / "linkedin_export"
    latest = make_archive(
        folder / "2026-11-16" / "Complete_LinkedInDataExport_11-16-2026.zip"
    )
    assert find_latest_archive(folder) == latest


@pytest.mark.parametrize("create_folder", [True, False])
def test_find_latest_archive_fails_without_any_zip(in_tmp, create_folder):
    folder = in_tmp / "linkedin_export"
    if create_folder:
        folder.mkdir()
    with pytest.raises(InitError, match="Aucune archive trouvée"):
        find_latest_archive(folder)


# --- Checking the archive ---------------------------------------------------


def test_check_archive_accepts_a_linkedin_export(in_tmp):
    check_archive(make_archive(in_tmp / "export.zip"))


def test_check_archive_accepts_an_export_with_one_file_only(in_tmp):
    # Every file is optional (docs/archive-files.md).
    check_archive(make_archive(in_tmp / "export.zip", {"Skills.csv": "Name\nSQL\n"}))


def test_check_archive_fails_when_the_file_is_missing(in_tmp):
    with pytest.raises(InitError, match="Fichier introuvable"):
        check_archive(in_tmp / "absent.zip")


def test_check_archive_fails_on_a_file_that_is_not_a_zip(in_tmp):
    fake = in_tmp / "export.zip"
    fake.write_text("ceci n'est pas un zip", encoding="utf-8")
    with pytest.raises(InitError, match="pas une archive .zip valide"):
        check_archive(fake)


def test_check_archive_fails_on_a_zip_without_linkedin_files(in_tmp):
    other = make_archive(in_tmp / "photos.zip", {"vacances.txt": "rien"})
    with pytest.raises(InitError, match="ne ressemble pas à un export LinkedIn"):
        check_archive(other)


# --- Running the command ----------------------------------------------------


def test_main_writes_the_profile_structure_as_json(in_tmp, capsys):
    zip_path = make_archive(in_tmp / "Complete_LinkedInDataExport_11-16-2026.zip")

    assert main([str(zip_path)]) == 0

    data = json.loads((in_tmp / OUTPUT_PATH).read_text(encoding="utf-8"))
    assert data["archive_date"] == "2026-11-16"
    assert data["identity"]["first_name"]["value"] == "Camille"
    assert data["experiences"][0]["title"]["value"] == "Data Analyst"
    assert [skill["value"] for skill in data["skills"]] == ["SQL", "Python"]
    assert "1 expérience(s)" in capsys.readouterr().out


def test_main_keeps_the_contact_details_apart(in_tmp):
    files = FICTIONAL_FILES | {
        "Email Addresses.csv": "Email Address,Primary\ncamille@example.com,Yes\n",
        "PhoneNumbers.csv": "Number,Type\n06 00 00 00 00,Mobile\n",
    }
    assert main([str(make_archive(in_tmp / "export.zip", files))]) == 0
    contact = json.loads((in_tmp / ARCHIVE_CONTACT_PATH).read_text(encoding="utf-8"))
    assert contact["email"]["value"] == "camille@example.com"
    assert contact["phones"][0]["value"] == "06 00 00 00 00"
    for path in (OUTPUT_PATH, QUESTIONS_PATH):
        text = (in_tmp / path).read_text(encoding="utf-8")
        assert "camille@example.com" not in text
        assert "06 00 00 00 00" not in text


def test_main_keeps_accents_readable_in_the_json(in_tmp):
    files = dict(FICTIONAL_FILES, **{"Skills.csv": "Name\nModélisation\n"})
    main([str(make_archive(in_tmp / "export.zip", files))])
    assert "Modélisation" in (in_tmp / OUTPUT_PATH).read_text(encoding="utf-8")


def test_main_finds_the_archive_without_a_path(in_tmp):
    make_archive(in_tmp / ARCHIVE_FOLDER / "Complete_LinkedInDataExport_11-16-2026.zip")
    assert main([]) == 0
    assert (in_tmp / OUTPUT_PATH).is_file()


def test_main_shows_a_clear_message_and_writes_nothing_on_error(in_tmp, capsys):
    assert main([str(in_tmp / "absent.zip")]) == 1

    captured = capsys.readouterr()
    assert "Fichier introuvable" in captured.err
    assert "Traceback" not in captured.err
    assert not (in_tmp / OUTPUT_PATH).exists()


def test_main_writes_the_questions_with_the_city_only(in_tmp, capsys):
    files = dict(FICTIONAL_FILES)
    files["Profile.csv"] = (
        "First Name,Last Name,Headline,Summary,Geo Location,Websites\n"
        'Camille,Martin,Data Analyst,,"Lyon, Auvergne-Rhône-Alpes, France",\n'
    )
    zip_path = make_archive(in_tmp / "export.zip", files)
    assert main([str(zip_path)]) == 0
    questions = json.loads(QUESTIONS_PATH.read_text(encoding="utf-8"))
    zone = next(q for q in questions["questions"] if q["key"] == "search_zones")
    assert zone["proposed"] == {"cv_location": "Lyon", "zone": "Auvergne-Rhône-Alpes"}
    assert (
        "Questions prêtes dans user_data/work/questions.json" in capsys.readouterr().out
    )
