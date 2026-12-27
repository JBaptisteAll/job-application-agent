"""Tests for `find-personal-data` (issue #33). Every value is fictional."""

import copy
import json
import shutil
import subprocess
from pathlib import Path

import pytest
from docx import Document
from pypdf import PdfWriter

from job_application_agent import personal_data
from job_application_agent.paths import ARCHIVE_FOLDER, USER_DATA, WORK
from job_application_agent.personal_data import (
    REPOSITORY_FILES,
    Value,
    file_text,
    main,
    real_values,
    simplified,
)
from job_application_agent.profile_reader import ReadError

PROFILE = {
    "identity": {
        "first_name": "Anne-Zoé",
        "last_name": "Durand-Témoin",
        "email": "az.durand@example.org",
        "phone": "+33 6 39 98 12 34",
        "linkedin_url": "https://www.linkedin.com/in/az-durand-temoin/",
        "github_url": None,
        "portfolio": "https://example.org/az",
    },
    "experiences": [{"company": "ABC"}, {"company": "ABC"}, {"company": None}],
    "education": [{"school": "Lycée du Lac"}],
    "projects": [{"name_fr": "Barque : suivi du lac", "name_en": None}],
}
SECRETS = ["Zoé", "Durand", "az.durand", "39 98 12 34", "Lycée du Lac", "ABC", "Barque"]


@pytest.fixture
def clone(tmp_path, monkeypatch):
    """A folder where the fictional person has one clean file."""
    root = tmp_path / "clone"
    (root / WORK).mkdir(parents=True)
    (root / ARCHIVE_FOLDER).mkdir()
    (root / WORK / "profile.json").write_text("Camille Exemple", encoding="utf-8")
    monkeypatch.chdir(root)
    real = copy.deepcopy(PROFILE)
    monkeypatch.setattr(personal_data, "read_profile", lambda root: (real, []))
    return root


def run(capsys) -> tuple[int, str]:
    """Run the command, and check that it never shows a real value."""
    code = main([str(Path("..") / "real")])
    captured = capsys.readouterr()
    shown = captured.out + captured.err
    assert [secret for secret in SECRETS if secret in shown] == []
    return code, shown


def word(path: Path, *runs: str) -> None:
    document = Document()
    paragraph = document.add_paragraph()
    for text in runs:
        paragraph.add_run(text)
    document.save(path)


# --- The command ------------------------------------------------------------


def test_nothing_found(clone, capsys):
    code, shown = run(capsys)
    assert code == 0
    assert "Fichiers lus : 1." in shown
    assert "Aucune de ces données n'a été trouvée." in shown
    assert "téléphone" in shown
    assert "mot témoin" in shown


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("Signé : ANNE ZOE", "prénom"),
        ("durand-\ntemoin", "nom"),
        ("AZ.Durand@example.org", "email"),
        ("06 39 98 12 34", "téléphone"),
        ("0639981234", "téléphone"),
        ("+33(0)6.39.98.12.34", "téléphone"),
        ("linkedin.com/in/az-durand-temoin", "lien LinkedIn"),
        ("chez ABC, à Lyon", "entreprise"),
        ("Lycee du lac", "école"),
        ("Le projet barque", "projet"),
        ("KUMQUAT-MESSAGES", "mot témoin"),
    ],
)
def test_a_value_is_found_however_it_is_written(clone, capsys, text, kind):
    (USER_DATA / "profil.md").write_text(text, encoding="utf-8")
    code, shown = run(capsys)
    assert code == 1
    (line,) = [line for line in shown.splitlines() if "user_data/profil.md" in line]
    assert kind in line


def test_a_short_company_is_not_a_part_of_a_word(clone, capsys):
    (USER_DATA / "profil.md").write_text("abcès, ABCD, 1ABC", encoding="utf-8")
    assert run(capsys)[0] == 0


def test_the_name_of_a_file_counts(clone, capsys):
    folder = USER_DATA / "applications"
    folder.mkdir()
    word(folder / "CV_Durand_Temoin.docx", "Camille Exemple")
    code = main([str(Path("..") / "real")])
    assert code == 1
    assert "nom" in capsys.readouterr().out


def test_an_unread_file_is_never_silent(clone, capsys):
    (WORK / "image.png").write_bytes(b"\x89PNG")
    (WORK / "cassé.docx").write_bytes(b"not a zip")
    (WORK / "cassé.pdf").write_bytes(b"not a pdf")
    code, shown = run(capsys)
    assert code == 1
    assert "image.png : type de fichier inconnu" in shown
    assert "cassé.docx : illisible" in shown
    assert "cassé.pdf : illisible" in shown


def test_the_export_and_the_readme_files_are_left_out(clone, capsys):
    (ARCHIVE_FOLDER / "export.zip").write_bytes(b"KUMQUAT")
    for path in REPOSITORY_FILES:
        path.parent.mkdir(exist_ok=True)
        path.write_text("KUMQUAT", encoding="utf-8")
    code, shown = run(capsys)
    assert code == 0
    assert "Fichiers lus : 1." in shown


def test_another_file_beside_the_export_is_read(clone, capsys):
    (ARCHIVE_FOLDER / "messages.csv").write_text("KUMQUAT", encoding="utf-8")
    assert run(capsys)[0] == 1


def test_the_folder_of_the_real_profile_is_refused(clone, capsys):
    assert main(["."]) == 1
    assert "c'est le même" in capsys.readouterr().err


def test_nothing_to_read_is_not_a_success(clone, capsys):
    (WORK / "profile.json").unlink()
    code, shown = run(capsys)
    assert code == 1
    assert "Aucun fichier à lire" in shown


def test_a_missing_real_profile_is_an_error(clone, capsys, monkeypatch):
    def missing(root):
        raise ReadError("fichier introuvable")

    monkeypatch.setattr(personal_data, "read_profile", missing)
    code, shown = run(capsys)
    assert code == 1
    assert "fichier introuvable" in shown


def test_a_value_missing_from_the_real_profile_is_reported(clone, capsys, monkeypatch):
    real = copy.deepcopy(PROFILE)
    real["identity"]["phone"] = None
    monkeypatch.setattr(personal_data, "read_profile", lambda root: (real, []))
    code, shown = run(capsys)
    assert code == 1
    assert "pas cherché : téléphone" in shown


# --- The files of the repository --------------------------------------------


@pytest.fixture
def published(clone):
    """The same folder, as a Git repository that ignores `user_data/`."""
    if shutil.which("git") is None:
        pytest.skip("needs git")
    subprocess.run(["git", "init", "--quiet"], cwd=clone, check=True)
    (clone / ".gitignore").write_text("user_data/\n", encoding="utf-8")
    (clone / "LICENSE").write_text("(c) Anne-Zoé Durand-Témoin", encoding="utf-8")
    return clone


def run_repository(capsys) -> tuple[int, str]:
    code = main(["--repository"])
    captured = capsys.readouterr()
    shown = captured.out + captured.err
    assert [secret for secret in SECRETS if secret in shown] == []
    return code, shown


def test_the_repository_is_clean(published, capsys):
    # Neither the profile, ignored by Git, nor the author of the license is a leak.
    (published / WORK / "profile.json").write_text("Durand-Témoin", encoding="utf-8")
    code, shown = run_repository(capsys)
    assert code == 0
    assert "Fichiers lus : 2." in shown
    assert "mot témoin" not in shown


@pytest.mark.parametrize("name", ["code.py", "Dockerfile", "réglages.yml"])
def test_a_real_value_in_a_file_of_the_repository_is_found(published, capsys, name):
    (published / name).write_text("# Chez ABC, avec Barque", encoding="utf-8")
    code, shown = run_repository(capsys)
    assert code == 1
    assert f"- {name} : entreprise, projet" in shown


def test_the_license_may_only_name_its_author(published, capsys):
    (published / "LICENSE").write_text("Durand-Témoin, 0639981234", encoding="utf-8")
    code, shown = run_repository(capsys)
    assert code == 1
    assert "- LICENSE : téléphone" in shown


def test_a_file_deleted_but_not_committed_is_left_out(published, capsys):
    (published / "code.py").write_text("ABC", encoding="utf-8")
    subprocess.run(["git", "add", "code.py"], cwd=published, check=True)
    (published / "code.py").unlink()
    assert run_repository(capsys)[0] == 0


def test_an_unread_file_of_the_repository_is_never_silent(published, capsys):
    (published / "image.png").write_bytes(b"\x89PNG")
    code, shown = run_repository(capsys)
    assert code == 1
    assert "image.png : illisible" in shown


def test_the_files_of_git_need_a_repository(clone, capsys, monkeypatch):
    # The folder of the tests could be inside another repository.
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(clone.parent))
    code, shown = run_repository(capsys)
    assert code == 1
    assert "racine du dépôt" in shown


def test_a_folder_or_the_option_is_needed(clone, capsys):
    with pytest.raises(SystemExit):
        main([])
    assert "--repository" in capsys.readouterr().err


# --- The values -------------------------------------------------------------


def test_the_same_company_is_searched_once():
    values, missing = real_values(PROFILE)
    assert [value.kind for value in values].count("entreprise") == 1
    assert missing == []


def test_a_word_for_everybody_is_not_a_company():
    real = copy.deepcopy(PROFILE)
    real["experiences"] = [{"company": "Freelance"}, {"company": "Auto-entrepreneur"}]
    kinds = [value.kind for value in real_values(real)[0]]
    assert "entreprise" not in kinds


def test_simplified():
    assert simplified("  Élan–Vital_du\nLac ") == "elan vital du lac"


# --- The files --------------------------------------------------------------


def test_a_word_cut_in_a_word_file_is_whole_again(tmp_path):
    word(tmp_path / "a.docx", "KUM", "QUAT")
    assert Value("mot témoin", "KUMQUAT").is_in(file_text(tmp_path / "a.docx"))


def test_two_paragraphs_of_a_word_file_stay_apart(tmp_path):
    document = Document()
    document.add_paragraph("ABC")
    document.add_paragraph("Lyon")
    document.save(tmp_path / "a.docx")
    company = Value("entreprise", "ABC", whole_word=True)
    assert company.is_in(file_text(tmp_path / "a.docx"))


def test_the_author_of_a_word_file_is_read(tmp_path):
    document = Document()
    document.core_properties.author = "KUMQUAT"
    document.save(tmp_path / "a.docx")
    assert "KUMQUAT" in file_text(tmp_path / "a.docx")


def test_the_author_of_a_pdf_file_is_read(tmp_path):
    writer = PdfWriter()
    writer.add_blank_page(100, 100)
    writer.add_metadata({"/Author": "KUMQUAT"})
    writer.write(tmp_path / "a.pdf")
    assert "KUMQUAT" in file_text(tmp_path / "a.pdf")


def test_claude_is_not_allowed_to_run_the_search_alone():
    settings = Path(__file__).parents[1] / ".claude" / "settings.json"
    allowed = json.loads(settings.read_text(encoding="utf-8"))["permissions"]["allow"]
    assert not any("find-personal-data" in rule for rule in allowed)
