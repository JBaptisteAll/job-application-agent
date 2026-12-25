"""Tests for the `write-profile` command. Every value comes from fictional fixtures."""

import json
from pathlib import Path

import pytest

from job_application_agent.init_profile import save_profile_data
from job_application_agent.paths import SNAPSHOT_PATH, WORK
from job_application_agent.write_profile import (
    AI_TEXTS_PATH,
    ANSWERS_PATH,
    OUTPUTS,
    PROFILE_DATA_PATH,
    main,
)

FIXTURES = Path(__file__).parent / "fixtures"
PROFIL, EXPERIENCES, PROJECTS = (Path(name) for name in OUTPUTS)


@pytest.fixture
def in_tmp(tmp_path, monkeypatch):
    """Run from an empty folder with the three fictional work files."""
    monkeypatch.chdir(tmp_path)
    (tmp_path / WORK).mkdir(parents=True)
    for path, name in [
        (ANSWERS_PATH, "onboarding_answers_fictif.json"),
        (AI_TEXTS_PATH, "ai_texts_fictif.json"),
    ]:
        (tmp_path / path).write_text(
            (FIXTURES / name).read_text(encoding="utf-8"), encoding="utf-8"
        )
    data = json.loads((FIXTURES / "profile_data_fictif.json").read_text("utf-8"))
    save_profile_data(data, PROFILE_DATA_PATH)
    return tmp_path


def test_main_writes_the_three_files(in_tmp):
    assert main([]) == 0
    for path in (PROFIL, EXPERIENCES, PROJECTS):
        text = (in_tmp / path).read_text(encoding="utf-8")
        assert text.startswith("---\n")
        assert "reviewed: false" in text


def test_main_counts_placeholders_outside_the_about_text(in_tmp, capsys):
    assert main([]) == 0
    out = capsys.readouterr().out
    assert "profil.md écrit : 0 [À COMPLÉTER], 0 [CHIFFRE ?]." in out
    assert "experiences.md écrit : 0 [À COMPLÉTER], 2 [CHIFFRE ?]." in out
    assert "Relis les trois fichiers" in out


def test_main_never_replaces_an_existing_file(in_tmp, capsys):
    (in_tmp / EXPERIENCES).write_text("mes corrections", encoding="utf-8")
    assert main([]) == 1
    assert (in_tmp / EXPERIENCES).read_text(encoding="utf-8") == "mes corrections"
    # None of the three files is written: they always come from the same run.
    assert not (in_tmp / PROFIL).exists()
    assert not (in_tmp / PROJECTS).exists()
    assert "experiences.md" in capsys.readouterr().err


def test_main_replaces_the_files_with_force(in_tmp):
    (in_tmp / PROFIL).write_text("mes corrections", encoding="utf-8")
    assert main(["--force"]) == 0
    assert "reviewed: false" in (in_tmp / PROFIL).read_text(encoding="utf-8")


def test_main_works_without_ai_texts(in_tmp, capsys):
    (in_tmp / AI_TEXTS_PATH).unlink()
    assert main([]) == 0
    assert "Aucun texte IA trouvé" in capsys.readouterr().out


def test_main_stops_without_answers(in_tmp, capsys):
    (in_tmp / ANSWERS_PATH).unlink()
    assert main([]) == 1
    assert "Fichier introuvable" in capsys.readouterr().err
    assert not any((in_tmp / path).exists() for path in OUTPUTS)


def test_main_stops_on_invalid_json(in_tmp, capsys):
    (in_tmp / PROFILE_DATA_PATH).write_text("[1, 2]", encoding="utf-8")
    assert main([]) == 1
    assert "objet JSON valide" in capsys.readouterr().err


def test_main_saves_the_profile_data_as_snapshot(in_tmp):
    assert main([]) == 0
    snapshot = json.loads((in_tmp / SNAPSHOT_PATH).read_text(encoding="utf-8"))
    assert snapshot == json.loads(
        (FIXTURES / "profile_data_fictif.json").read_text(encoding="utf-8")
    )


def test_main_saves_the_snapshot_with_force(in_tmp):
    (in_tmp / PROFIL).write_text("mes corrections", encoding="utf-8")
    assert main(["--force"]) == 0
    assert (in_tmp / SNAPSHOT_PATH).exists()


def test_main_keeps_the_snapshot_when_it_writes_nothing(in_tmp):
    (in_tmp / PROFIL).write_text("mes corrections", encoding="utf-8")
    (in_tmp / SNAPSHOT_PATH).write_text("ancienne copie", encoding="utf-8")
    assert main([]) == 1
    assert (in_tmp / SNAPSHOT_PATH).read_text(encoding="utf-8") == "ancienne copie"


def test_main_saves_no_snapshot_on_error(in_tmp):
    (in_tmp / ANSWERS_PATH).unlink()
    assert main([]) == 1
    assert not (in_tmp / SNAPSHOT_PATH).exists()
