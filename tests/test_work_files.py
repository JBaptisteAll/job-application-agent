"""Tests for the start of an application (issue #130). Every value is fictional."""

import json
import os
from pathlib import Path

import pytest

from job_application_agent.entries_writer import render_experiences, render_projects
from job_application_agent.paths import (
    ANALYSIS_NAME,
    ANSWERS_PATH,
    APPLICATION_TEXTS_PATH,
    APPLICATION_WORK_PATHS,
    APPLICATIONS_FOLDER,
    CONTACT_PATH,
    EXPERIENCES_PATH,
    OFFER_FACTS_PATH,
    OFFER_NAME,
    OFFER_PATH,
    PROFIL_PATH,
    PROFILE_PATH,
    PROJECTS_PATH,
    TEXTS_NAME,
    WORK,
)
from job_application_agent.profile_writer import render_profil
from job_application_agent.read_profile import main

FIXTURES = Path(__file__).parent / "fixtures"
DRAFT = "application_texts_draft.json"


def write(path: Path, content) -> None:
    text = content if isinstance(content, str) else json.dumps(content)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def read(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def contents(root: Path) -> dict[str, str]:
    """Every file of a folder, with its text."""
    return {
        path.relative_to(root).as_posix(): path.read_text(encoding="utf-8")
        for path in root.rglob("*")
        if path.is_file()
    }


@pytest.fixture
def user(tmp_path, monkeypatch):
    """A profile, and an application whose work files are still there."""
    monkeypatch.chdir(tmp_path)
    names = ["profile_data", "onboarding_answers", "ai_texts"]
    data = [read(FIXTURES / f"{name}_fictif.json") for name in names]
    for path, render in (
        (PROFIL_PATH, render_profil),
        (EXPERIENCES_PATH, render_experiences),
        (PROJECTS_PATH, render_projects),
    ):
        write(path, render(*data, "2026-12-03"))
    write(ANSWERS_PATH, {"remote": "hybride"})
    for path in APPLICATION_WORK_PATHS:
        write(path, "ancienne offre")
    write(APPLICATION_TEXTS_PATH, {"folder": "exemple-sa_2026-12-26", "letter": "A"})
    return tmp_path


def application(name: str = "exemple-sa_2026-12-26", texts=None) -> Path:
    folder = APPLICATIONS_FOLDER / name
    write(folder / OFFER_NAME, f"Offre de {name}")
    write(folder / ANALYSIS_NAME, {"facts": {"title": f"Poste de {name}"}})
    if texts is not None:
        write(folder / TEXTS_NAME, texts)
    return folder


# --- A new application --------------------------------------------------------


def test_a_new_application_clears_the_previous_one_only(user, capsys):
    folder = application(texts=read(APPLICATION_TEXTS_PATH))
    before = contents(folder)
    assert main(["--new-application"]) == 0
    assert not any(path.exists() for path in APPLICATION_WORK_PATHS)
    # The profile, the contact details and the onboarding stay.
    assert {path.name for path in WORK.iterdir()} == {
        PROFILE_PATH.name,
        CONTACT_PATH.name,
        ANSWERS_PATH.name,
    }
    # These texts are already in the folder: no draft is needed.
    assert contents(folder) == before
    assert "Brouillon" not in capsys.readouterr().out


def test_without_an_option_the_work_files_never_change(user):
    before = {path: path.read_text("utf-8") for path in APPLICATION_WORK_PATHS}
    assert main([]) == 0
    after = {path: path.read_text("utf-8") for path in APPLICATION_WORK_PATHS}
    assert after == before


def test_nothing_is_cleared_when_the_profile_cannot_be_read(user):
    PROFIL_PATH.unlink()
    assert main(["--new-application"]) == 1
    assert all(path.exists() for path in APPLICATION_WORK_PATHS)


def test_the_first_application_has_nothing_to_clear(user, capsys):
    for path in APPLICATION_WORK_PATHS:
        path.unlink()
    assert main(["--new-application"]) == 0
    assert "Brouillon" not in capsys.readouterr().out


# --- The draft ----------------------------------------------------------------


def test_texts_that_never_became_documents_are_kept(user, capsys):
    folder = application()
    assert main(["--new-application"]) == 0
    assert read(folder / DRAFT)["letter"] == "A"
    assert f"gardé : {(folder / DRAFT).as_posix()}" in capsys.readouterr().out


def test_a_draft_never_replaces_a_file(user):
    folder = application(texts={"letter": "documents"})
    write(folder / DRAFT, {"letter": "first draft"})
    assert main(["--new-application"]) == 0
    assert read(folder / TEXTS_NAME)["letter"] == "documents"
    assert read(folder / DRAFT)["letter"] == "first draft"
    assert read(folder / "application_texts_draft_2.json")["letter"] == "A"


def test_the_same_draft_is_kept_once(user):
    folder = application()
    texts = APPLICATION_TEXTS_PATH.read_text(encoding="utf-8")
    assert main(["--new-application"]) == 0
    write(APPLICATION_TEXTS_PATH, texts)
    assert main(["--new-application"]) == 0
    assert len(list(folder.glob("*draft*"))) == 1


@pytest.mark.parametrize(
    "texts",
    [
        "{",
        "[]",
        {},
        {"folder": None},
        {"folder": "inconnue_2026-12-26"},
        {"folder": "../../ailleurs"},
        {"folder": ".."},
    ],
)
def test_texts_of_no_application_are_cleared(user, texts):
    application()
    write(user / "ailleurs" / ANALYSIS_NAME, {})
    before = contents(user / "ailleurs") | contents(APPLICATIONS_FOLDER)
    write(APPLICATION_TEXTS_PATH, texts)
    assert main(["--new-application"]) == 0
    assert not APPLICATION_TEXTS_PATH.exists()
    assert contents(user / "ailleurs") | contents(APPLICATIONS_FOLDER) == before


# --- An application already analysed ------------------------------------------


@pytest.mark.parametrize("parent", ["user_data/applications/", ""])
def test_an_application_is_resumed(user, capsys, parent):
    previous = application()
    folder = application("autre_2026-12-20", texts={"letter": "B"})
    before = contents(folder)
    assert main(["--resume", f"{parent}autre_2026-12-20"]) == 0
    assert OFFER_PATH.read_text(encoding="utf-8") == "Offre de autre_2026-12-20"
    assert read(OFFER_FACTS_PATH) == {"title": "Poste de autre_2026-12-20"}
    assert read(APPLICATION_TEXTS_PATH) == {"letter": "B"}
    assert contents(folder) == before
    # The texts of the previous application are kept as a draft.
    assert read(previous / DRAFT)["letter"] == "A"
    out = capsys.readouterr().out
    assert "Candidature reprise : user_data/applications/autre_2026-12-20\n" in out
    assert "Textes : dernière version des documents" in out


@pytest.mark.parametrize(
    ("latest", "line"), [(DRAFT, "brouillon"), (TEXTS_NAME, "dernière version")]
)
def test_the_most_recent_texts_are_put_back(user, capsys, latest, line):
    folder = application("autre_2026-12-20", texts={"letter": TEXTS_NAME})
    write(folder / DRAFT, {"letter": DRAFT})
    for name in (DRAFT, TEXTS_NAME):
        day = 2_000_000 if name == latest else 1_000_000
        os.utime(folder / name, (day, day))
    assert main(["--resume", folder.as_posix()]) == 0
    assert read(APPLICATION_TEXTS_PATH)["letter"] == latest
    assert f"Textes : {line}" in capsys.readouterr().out


def test_an_application_without_texts_is_resumed(user, capsys):
    folder = application("autre_2026-12-20")
    assert main(["--resume", folder.as_posix()]) == 0
    assert not APPLICATION_TEXTS_PATH.exists()
    assert "Textes : aucun" in capsys.readouterr().out


@pytest.mark.parametrize("given", ["inconnue", "user_data", ".", "https://example.com"])
def test_another_folder_is_refused_and_clears_nothing(user, capsys, given):
    application()
    assert main(["--resume", given]) == 1
    assert f"Aucune analyse dans {given}" in capsys.readouterr().err
    assert all(path.exists() for path in APPLICATION_WORK_PATHS)
