"""Tests for `check-ready` (issue #25). Every file is fictional."""

import pytest

from job_application_agent.paths import USER_DATA
from job_application_agent.readiness import (
    find_gaps,
    is_reviewed,
    lines_label,
    main,
    placeholder_lines,
    short_message,
)

ABOUT = (
    "> **À propos de ce fichier**\n"
    "> - Remplace chaque `[À COMPLÉTER]` et chaque `[CHIFFRE ?]`.\n"
)


def profile_file(reviewed: str = "true", body: str = "Texte complet.\n") -> str:
    return f"---\nschema_version: 1\nreviewed: {reviewed}\n---\n\n{ABOUT}\n{body}"


@pytest.fixture
def folder(tmp_path, monkeypatch):
    """`user_data/`, with the three files complete and reviewed."""
    folder = tmp_path / USER_DATA
    folder.mkdir()
    for name in ("profil.md", "experiences.md", "projets.md"):
        (folder / name).write_text(profile_file(), encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    return folder


def messages(gaps) -> list[tuple[str, str]]:
    return [(gap.file, gap.message) for gap in gaps]


# --- Reading one file --------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (profile_file("true"), True),
        (profile_file("True"), True),
        (profile_file("false"), False),
        (profile_file("oui"), False),
        ("---\nschema_version: 1\n---\nreviewed: true\n", False),
        ("reviewed: true\n", False),
        ("", False),
    ],
)
def test_is_reviewed(text, expected):
    assert is_reviewed(text) is expected


def test_placeholders_of_the_about_text_are_skipped():
    text = profile_file(body="- Téléphone : [À COMPLÉTER]\n")
    assert placeholder_lines(text, "[À COMPLÉTER]") == [9]
    assert placeholder_lines(text, "[CHIFFRE ?]") == []


@pytest.mark.parametrize(
    ("lines", "expected"),
    [
        ([4], "ligne 4"),
        ([4, 9], "lignes 4, 9"),
        ([1, 2, 3, 4, 5, 6, 7], "lignes 1, 2, 3, 4, 5, …"),
    ],
)
def test_lines_label(lines, expected):
    assert lines_label(lines) == expected


# --- The three files ---------------------------------------------------------------


def test_complete_and_reviewed_files_have_no_gap(folder):
    assert find_gaps(folder.parent) == []


def test_missing_files_are_listed(folder):
    (folder / "projets.md").unlink()
    assert messages(find_gaps(folder.parent)) == [
        ("user_data/projets.md", "fichier absent")
    ]


def test_every_gap_is_listed_with_its_lines(folder):
    body = "- LinkedIn : [À COMPLÉTER]\n- GitHub : [À COMPLÉTER]\n"
    (folder / "profil.md").write_text(profile_file("false", body), encoding="utf-8")
    body = "- Gain de [CHIFFRE ?] heures par semaine\n"
    (folder / "experiences.md").write_text(profile_file(body=body), encoding="utf-8")
    assert messages(find_gaps(folder.parent)) == [
        ("user_data/profil.md", "pas encore relu"),
        ("user_data/profil.md", "2 [À COMPLÉTER] (lignes 9, 10)"),
        ("user_data/experiences.md", "1 [CHIFFRE ?] (ligne 9)"),
    ]


def test_every_gap_comes_with_an_advice(folder):
    (folder / "profil.md").write_text(
        profile_file("false", "[À COMPLÉTER] [CHIFFRE ?]\n"), encoding="utf-8"
    )
    (folder / "projets.md").unlink()
    gaps = find_gaps(folder.parent)
    assert len(gaps) == 4
    assert all(gap.advice for gap in gaps)


def test_a_file_saved_with_an_invisible_mark_is_read(folder):
    # Some editors on Windows add it (BOM): a reviewed file looked unreviewed.
    (folder / "profil.md").write_text(profile_file(), encoding="utf-8-sig")
    assert find_gaps(folder.parent) == []


@pytest.mark.parametrize(
    ("profil", "projets", "expected"),
    [
        (("true", "Texte.\n"), ("true", "Texte.\n"), None),
        (
            ("false", "Texte.\n"),
            ("true", "Texte.\n"),
            "Profil pas encore relu : profil.md. ",
        ),
        (
            ("false", "- Ville : [À COMPLÉTER]\n"),
            ("false", "- Gain : [CHIFFRE ?]\n"),
            (
                "Profil pas encore relu : profil.md, projets.md. Il reste aussi 2 valeurs "
                "à compléter. "
            ),
        ),
        (
            ("true", "- Ville : [À COMPLÉTER]\n"),
            ("true", "Texte.\n"),
            "Il reste 1 valeur à compléter dans ton profil. ",
        ),
    ],
)
def test_the_short_message_takes_one_line(folder, profil, projets, expected):
    (folder / "profil.md").write_text(profile_file(*profil), encoding="utf-8")
    (folder / "projets.md").write_text(profile_file(*projets), encoding="utf-8")
    if expected:
        expected += "Tu peux continuer. Détail : `uv run check-ready`."
    assert short_message(find_gaps(folder.parent)) == expected


# --- Command -----------------------------------------------------------------------


def test_main_without_gap(folder, capsys):
    assert main([]) == 0
    assert "Profil prêt" in capsys.readouterr().out


def test_main_lists_the_gaps_and_never_blocks(folder, capsys):
    (folder / "profil.md").write_text(
        profile_file("false", "- Téléphone : [À COMPLÉTER]\n"), encoding="utf-8"
    )
    (folder / "projets.md").unlink()
    assert main([]) == 0
    out = capsys.readouterr().out
    assert "Il manque des fichiers de profil" in out
    assert "user_data/profil.md : pas encore relu" in out
    assert "user_data/profil.md : 1 [À COMPLÉTER] (ligne 9)" in out
    assert "user_data/projets.md : fichier absent" in out
    assert "→ Lance /init-profil" in out


def test_main_with_every_file_says_the_profile_works(folder, capsys):
    (folder / "profil.md").write_text(profile_file("false"), encoding="utf-8")
    assert main([]) == 0
    out = capsys.readouterr().out
    assert "Ton profil fonctionne déjà" in out
    assert "user_data/profil.md : pas encore relu" in out


def test_main_without_any_file_never_blocks(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert main([]) == 0
    assert capsys.readouterr().out.count("fichier absent") == 3


# --- Style portrait (issue #76) ----------------------------------------------------

PORTRAIT_EMPTY = (
    "## 12. Style d'écriture\n\n"
    "- **Sources** : lettres <!-- src: user -->\n\n"
    "### Portrait <!-- src: ai -->\n\n"
    "[À COMPLÉTER]\n"
)


def test_an_empty_portrait_is_listed_with_its_own_advice(folder):
    (folder / "profil.md").write_text(
        profile_file(body=PORTRAIT_EMPTY), encoding="utf-8"
    )
    gaps = find_gaps()
    assert len(gaps) == 1
    assert gaps[0].message.startswith("portrait de style vide (ligne ")
    assert "user_data/cover_letters/" in gaps[0].advice


def test_an_empty_portrait_is_not_counted_twice(folder):
    body = "Ville : [À COMPLÉTER]\n\n" + PORTRAIT_EMPTY
    (folder / "profil.md").write_text(profile_file(body=body), encoding="utf-8")
    assert [gap.message.split(" (")[0] for gap in find_gaps()] == [
        "1 [À COMPLÉTER]",
        "portrait de style vide",
    ]


def test_a_written_portrait_is_not_a_gap(folder):
    body = PORTRAIT_EMPTY.replace("[À COMPLÉTER]", "Ton direct, phrases courtes.")
    (folder / "profil.md").write_text(profile_file(body=body), encoding="utf-8")
    assert find_gaps() == []
