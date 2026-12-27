"""Tests for `read-profile` (issue #27). Every value is fictional."""

import json
from pathlib import Path

import pytest

from job_application_agent.entries_writer import render_experiences, render_projects
from job_application_agent.paths import (
    CONTACT_PATH,
    EXPERIENCES_PATH,
    PROFIL_PATH,
    PROFILE_PATH,
    PROJECTS_PATH,
)
from job_application_agent.profile_writer import render_profil
from job_application_agent.read_profile import main

FIXTURES = Path(__file__).parent / "fixtures"


# The point b3 of the fictional file, written with `[CHIFFRE ?]`.
LEFT_OUT = (
    "Écarté de tes CV, car il manque un chiffre :\n"
    "- user_data/experiences.md, ligne 42 : « Réduction du reporting manuel de "
    "[CHIFFRE ?] heures par semaine »\n"
    "Mets le vrai chiffre, ou réécris la phrase sans lui."
)


def load(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


@pytest.fixture
def folder(tmp_path, monkeypatch):
    """The three profile files, as just written by `write-profile`."""
    monkeypatch.chdir(tmp_path)
    PROFIL_PATH.parent.mkdir()
    for path, render in (
        (PROFIL_PATH, render_profil),
        (EXPERIENCES_PATH, render_experiences),
        (PROJECTS_PATH, render_projects),
    ):
        text = render(
            load("profile_data_fictif.json"),
            load("onboarding_answers_fictif.json"),
            load("ai_texts_fictif.json"),
            "2026-12-03",
        )
        path.write_text(text, encoding="utf-8")
    return tmp_path


def replace(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def test_the_three_files_are_written_in_one_result(folder, capsys):
    replace(EXPERIENCES_PATH, "reviewed: false", "reviewed: true")
    assert main([]) == 0
    captured = capsys.readouterr()
    assert captured.err == ""
    assert captured.out == (
        "user_data/work/profile.json écrit : 1 expérience, 2 projets, 9 compétences.\n"
        f"\n{LEFT_OUT}\n"
        "\nProfil pas encore relu : profil.md, projets.md. Il reste aussi 3 valeurs à "
        "compléter. Tu peux continuer. Détail : `uv run check-ready`.\n"
    )
    profile = json.loads(PROFILE_PATH.read_text(encoding="utf-8"))
    assert list(profile) == [
        "front_matter",
        "identity",
        "search",
        "positioning",
        "education",
        "skills",
        "certifications",
        "languages",
        "volunteering",
        "references_on_request",
        "style",
        "misc",
        "experiences",
        "projects",
    ]
    reviewed = {
        key: value["reviewed"] for key, value in profile["front_matter"].items()
    }
    assert reviewed == {"profil": False, "experiences": True, "projects": False}
    assert profile["experiences"][0]["id"] == "exemple-sa-2024-03"
    assert profile["projects"][0]["id"] == "suivi-des-ventes"


def test_a_long_list_of_points_left_out_is_cut(folder, capsys):
    text = EXPERIENCES_PATH.read_text(encoding="utf-8")
    points = [
        f"- `b{n}` FR : Aide de [CHIFFRE ?] équipes ({n})\n" for n in range(4, 10)
    ]
    EXPERIENCES_PATH.write_text(text + "".join(points), encoding="utf-8")
    assert main([]) == 0
    out = capsys.readouterr().out
    assert out.count("[CHIFFRE ?]") == 5
    assert "- et 2 autres : `uv run check-ready`\nMets le vrai chiffre" in out


def test_no_point_left_out_gives_no_message(folder, capsys):
    text = EXPERIENCES_PATH.read_text(encoding="utf-8")
    EXPERIENCES_PATH.write_text(text.replace("[CHIFFRE ?]", "4"), encoding="utf-8")
    assert main([]) == 0
    assert "Écarté" not in capsys.readouterr().out


def test_the_contact_details_are_apart(folder):
    assert main([]) == 0
    text = PROFILE_PATH.read_text(encoding="utf-8")
    assert "camille.martin@example.com" not in text
    assert '"phone"' not in text and '"email"' not in text
    contact = json.loads(CONTACT_PATH.read_text(encoding="utf-8"))
    assert list(contact) == ["email", "phone"]
    assert contact["email"] == "camille.martin@example.com"


def test_a_skipped_line_shows_no_contact_detail(folder, capsys):
    replace(
        PROFIL_PATH,
        "- Nom : Martin",
        "- Tel : 06 00 00 00 00\n- Mel : camille@example.com\n- Nom : Martin",
    )
    assert main([]) == 0
    out = capsys.readouterr().out
    assert "« - Tel : [téléphone] »" in out
    assert "« - Mel : [email] »" in out


def test_the_accents_are_readable_in_the_file(folder):
    main([])
    assert "École Exemple" in PROFILE_PATH.read_text(encoding="utf-8")


def test_skipped_lines_are_listed_and_never_block(folder, capsys):
    replace(PROFIL_PATH, "- Nom : Martin", "- Twitter : @camille\n- Nom : Martin")
    replace(PROJECTS_PATH, "- Stack : ", "- Outils : ")
    assert main([]) == 0
    out = capsys.readouterr().out
    assert "À vérifier dans tes fichiers :\n- user_data/profil.md, ligne " in out
    assert "\n- user_data/projets.md, ligne " in out
    assert PROFILE_PATH.exists()


def test_every_unreadable_file_is_listed_and_the_former_result_deleted(folder, capsys):
    assert main([]) == 0
    capsys.readouterr()
    PROFIL_PATH.unlink()
    replace(PROJECTS_PATH, "---\n", "")
    assert main([]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "user_data/profil.md : fichier introuvable" in captured.err
    assert "user_data/projets.md, ligne 1 : " in captured.err
    assert not PROFILE_PATH.exists()
    assert not CONTACT_PATH.exists()


def test_the_profile_files_are_never_changed(folder):
    paths = (PROFIL_PATH, EXPERIENCES_PATH, PROJECTS_PATH)
    before = [path.read_bytes() for path in paths]
    main([])
    assert [path.read_bytes() for path in paths] == before
