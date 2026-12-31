"""Changing the language of an existing profile (issue #55).

`tests/fixtures/former/` holds three files written before #55, with the former
French marks. They are never written again: they prove that a profile that
already exists keeps working. Every person is fictional.
"""

import copy
import json
from pathlib import Path

import pytest

from job_application_agent import (
    entries_writer,
    init_profile,
    language_switch,
    profile_writer,
)
from job_application_agent.entries_reader import read_experiences, read_projects
from job_application_agent.language import set_language
from job_application_agent.language_switch import (
    PROFILE_PATHS,
    SwitchError,
    split_comment,
    switch_language,
)
from job_application_agent.markers import FORMS
from job_application_agent.paths import EXPERIENCES_PATH, PROFIL_PATH, PROJECTS_PATH
from job_application_agent.profile_reader import read_profil

FIXTURES = Path(__file__).parent / "fixtures"
FORMER = {path: FIXTURES / "former" / path.name for path in PROFILE_PATHS}
RENDER = {
    PROFIL_PATH: profile_writer.render_profil,
    EXPERIENCES_PATH: entries_writer.render_experiences,
    PROJECTS_PATH: entries_writer.render_projects,
}


def load(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def written(language: str, one_degree: bool = False) -> dict[Path, str]:
    """The three files that `write-profile` writes in a language.

    With `one_degree`, the English lines of the education are left out, as in a
    profile written before #136.
    """
    set_language(language)
    answers = load("onboarding_answers_fictif.json") | {"interface_language": language}
    data = load("profile_data_fictif.json"), answers, load("ai_texts_fictif.json")
    texts = {path: render(*data, "2026-12-03") for path, render in RENDER.items()}
    set_language("fr")
    if one_degree:
        lines = texts[PROFIL_PATH].split("\n")
        names = ("Diplôme (EN)", "Domaine (EN)", "Degree (EN)", "Field of study (EN)")
        starts = tuple(f"- {name}" for name in names)
        texts[PROFIL_PATH] = "\n".join(
            line for line in lines if not line.startswith(starts)
        )
    return texts


@pytest.fixture
def root(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "user_data").mkdir()
    return tmp_path


def save(root: Path, texts: dict[Path, str]) -> None:
    for path, text in texts.items():
        (root / path).write_text(text, encoding="utf-8")


def saved(root: Path) -> dict[Path, str]:
    return {path: (root / path).read_text(encoding="utf-8") for path in PROFILE_PATHS}


def read(root: Path) -> list:
    """What the next steps read, without the language itself."""
    profil, first = read_profil(root / PROFIL_PATH, "profil.md")
    front, experiences, second = read_experiences(root / EXPERIENCES_PATH, "e")
    other, projects, third = read_projects(root / PROJECTS_PATH, "p")
    for header in (profil["front_matter"], front, other):
        header.pop("interface_language")
    figures = [item for item in [*first, *second, *third] if not item.missing_figure]
    assert figures == []
    return [profil, front, experiences, other, projects]


def former() -> dict[Path, str]:
    return {path: file.read_text(encoding="utf-8") for path, file in FORMER.items()}


# --- The same profile in every form -------------------------------------------


def test_a_profile_written_before_is_read_like_a_new_one(root):
    results = []
    for texts in (former(), written("fr", True), written("en", True)):
        save(root, texts)
        results.append(read(root))
    assert results[0] == results[1] == results[2]
    # Hidden and missing values never reach the next steps.
    assert results[0][0]["identity"]["hidden_links"] == ["github_url"]


def test_an_english_profile_holds_no_french_label(root):
    profil = written("en")[PROFIL_PATH]
    assert "interface_language: en" in profil
    assert "> **About this file**" in profil
    assert "- Target roles: Data Analyst" in profil
    assert "- Remote work: hybrid" in profil
    assert "- End: present" in profil
    for word in ("Postes visés", "hybride", "préavis", "présent", "oui", "Voir ["):
        assert word not in profil


ALL_MARKS = [form for forms in FORMS.values() for form in forms]


@pytest.mark.parametrize("language", ["fr", "en"])
@pytest.mark.parametrize("mark", ALL_MARKS)
def test_no_mark_ever_reaches_the_next_steps(root, language, mark):
    texts = written(language)
    link, point = "https://example.com/camille", "pour les équipes commerciales"
    assert link in texts[PROFIL_PATH] and point in texts[EXPERIENCES_PATH]
    texts[PROFIL_PATH] = texts[PROFIL_PATH].replace(link, mark)
    texts[EXPERIENCES_PATH] = texts[EXPERIENCES_PATH].replace(point, mark)
    save(root, texts)
    profil, _, experiences, _, _ = read(root)
    assert profil["identity"]["portfolio"] is None
    shown = json.dumps([profil, experiences], ensure_ascii=False)
    assert mark not in shown


# --- The change ---------------------------------------------------------------


@pytest.mark.parametrize("one_degree", [True, False])
def test_the_files_look_as_if_written_in_english(root, one_degree):
    save(root, former() if one_degree else written("fr"))
    before = read(root)
    result = switch_language("en")
    assert result.changed
    assert read(root) == before
    new, expected = saved(root), written("en", one_degree)
    assert new[PROFIL_PATH] == expected[PROFIL_PATH]
    assert new[EXPERIENCES_PATH] == expected[EXPERIENCES_PATH]
    # The name in the title of a project is the user's: it stays as it is.
    projects = new[PROJECTS_PATH]
    for french, english in (
        ("suivi-des-ventes: Suivi des ventes", "suivi-des-ventes: Sales Tracker"),
        ("analyse-rh: Analyse RH", "analyse-rh: HR Analysis"),
    ):
        projects = projects.replace(f"### {french}", f"### {english}")
    assert projects == expected[PROJECTS_PATH]
    assert "### suivi-des-ventes: Suivi des ventes" in new[PROJECTS_PATH]


def test_the_change_can_be_undone(root):
    save(root, written("fr"))
    switch_language("en")
    switch_language("fr")
    assert saved(root) == written("fr")


def test_the_former_files_are_kept(root):
    save(root, former())
    backup = switch_language("en").backup
    assert backup.parent.as_posix() == "user_data/backups"
    kept = {path: (root / backup / path.name).read_text("utf-8") for path in former()}
    assert kept == former()


def test_the_same_language_changes_nothing(root):
    save(root, former())
    result = switch_language("fr")
    assert not result.changed
    assert saved(root) == former()
    assert not (root / "user_data/backups").exists()


def test_a_header_changed_by_hand_does_not_hide_the_labels(root):
    texts = written("fr")
    texts = {
        path: text.replace("interface_language: fr", "interface_language: en")
        for path, text in texts.items()
    }
    save(root, texts)
    assert switch_language("en").changed
    assert "## 2. Job search" in saved(root)[PROFIL_PATH]


# --- What the user wrote ------------------------------------------------------

NOTE = """\

Dans mon équipe :
- Rôle : référent dbt
- Télétravail : oui
- Fin : présent
- Exclusions : lignes vides
| Compétence (FR) | oui |
### Télétravail
"""


def test_a_text_of_the_user_is_never_translated(root):
    texts = written("fr")
    profil = texts[PROFIL_PATH].replace(
        "Data Analyst passionnée par la visualisation de données.\n",
        f"Data Analyst passionnée.\n{NOTE}",
    )
    projects = texts[PROJECTS_PATH].replace(
        "par région.\n\n", f"par région.\n{NOTE}\n", 1
    )
    assert NOTE in profil and NOTE in projects
    save(root, texts | {PROFIL_PATH: profil, PROJECTS_PATH: projects})
    switch_language("en")
    assert NOTE in saved(root)[PROFIL_PATH]
    assert NOTE in saved(root)[PROJECTS_PATH]


def test_a_section_title_of_the_user_stays(root):
    texts = written("fr")
    texts[PROFIL_PATH] = texts[PROFIL_PATH].replace("## 5. Formation", "## 5. Études")
    save(root, texts)
    switch_language("en")
    profil = saved(root)[PROFIL_PATH]
    assert "## 5. Études" in profil
    assert "- School: École Exemple" in profil


def test_what_the_user_hides_stays_hidden(root):
    texts = former()
    texts[PROJECTS_PATH] = texts[PROJECTS_PATH].replace(
        "- Afficher : oui", "- À ne pas citer : chiffre d'affaires\n- Afficher : non", 1
    )
    save(root, texts)
    switch_language("en")
    text = saved(root)[PROJECTS_PATH]
    assert "- Exclusions: chiffre d'affaires\n- Visible: no" in text
    assert [item["id"] for item in read(root)[4]] == ["analyse-rh"]


def test_nothing_is_written_when_a_value_would_change(root, monkeypatch):
    save(root, written("fr"))
    real = language_switch.switch_text

    def wrong(path, text):
        return real(path, text).replace("Camille", "Camila")

    monkeypatch.setattr(language_switch, "switch_text", wrong)
    with pytest.raises(SwitchError, match=r"profil\.md"):
        switch_language("en")
    assert saved(root) == written("fr")
    assert not (root / "user_data/backups").exists()


def test_a_file_that_cannot_be_read_stops_the_change(root):
    texts = written("fr")
    texts[EXPERIENCES_PATH] = "Rien ici"
    save(root, texts)
    with pytest.raises(SwitchError, match=r"experiences\.md"):
        switch_language("en")
    assert saved(root)[PROFIL_PATH] == texts[PROFIL_PATH]


# --- The command --------------------------------------------------------------


def test_init_profil_changes_the_language_of_an_existing_profile(root, capsys):
    save(root, former())
    assert init_profile.main(["--language", "en"]) == 0
    shown = capsys.readouterr().out
    assert "Your profile is now in English" in shown
    assert "/update-profil" in shown
    # No archive is read, and no question is asked again.
    assert not (root / "user_data/work").exists()

    assert init_profile.main(["--language", "en"]) == 0
    assert "already in English" in capsys.readouterr().out


def test_init_profil_shows_the_error_and_stops(root, capsys):
    texts = copy.deepcopy(written("fr"))
    texts[PROJECTS_PATH] = "Rien ici"
    save(root, texts)
    assert init_profile.main(["--language", "en"]) == 1
    assert "No file was changed." in capsys.readouterr().err


@pytest.mark.parametrize(
    ("line", "text", "comment"),
    [
        ("Lyon <!-- src: user -->", "Lyon", " <!-- src: user -->"),
        ("Lyon <!-- src: ai -->  ", "Lyon", " <!-- src: ai -->  "),
        ("<!-- src: ai -->", "", "<!-- src: ai -->"),
        ("Lyon", "Lyon", ""),
        ("", "", ""),
        # Not a comment at the end of the line: nothing is cut.
        ("<!-- src: ai --> Lyon", "<!-- src: ai --> Lyon", ""),
        ("Lyon <!-- src: ai", "Lyon <!-- src: ai", ""),
        ("Bronze --> silver -->", "Bronze --> silver -->", ""),
        ("Lyon <!-->", "Lyon <!-->", ""),
    ],
)
def test_a_line_is_cut_at_the_comment_of_its_end(line, text, comment):
    assert split_comment(line) == (text, comment)
