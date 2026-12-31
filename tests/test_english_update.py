"""`/update-profil` on a profile in French or in English (issue #55).

The same new archive must add the same entries to both, and every message must be
in the interface language. Every value is fictional. No AI is called.
"""

import json
import re
from pathlib import Path

import pytest
from test_english_onboarding import FRENCH, run
from test_init_profile import make_archive
from test_update_profile import (
    FIXTURES,
    NEW_AI_TEXTS,
    NEW_FILES,
    NEW_NAME,
    PREVIOUS_FILES,
    PREVIOUS_NAME,
)

from job_application_agent import (
    init_profile,
    language_switch,
    text_checks,
    update_profile,
    write_profile,
)
from job_application_agent.labels import LABELS
from job_application_agent.paths import (
    AI_TEXTS_PATH,
    ANSWERS_PATH,
    ARCHIVE_FOLDER,
    EXPERIENCES_PATH,
    PROFIL_PATH,
    PROJECTS_PATH,
    UPDATE_REPORT_PATH,
)
from job_application_agent.read_profile import read_profile

ROOT = Path(__file__).parents[1]
SKILL = (ROOT / ".claude/skills/update-profil/SKILL.md").read_text(encoding="utf-8")
PROFILE_FILES = (PROFIL_PATH, EXPERIENCES_PATH, PROJECTS_PATH)
# One more experience text, so that a skill is found in it (issue #75).
AI_TEXTS = NEW_AI_TEXTS | {
    "found_skills": [
        {
            "name": "PySpark",
            "name_fr": "PySpark",
            "name_en": "PySpark",
            "found_in": ["autre-sa-2027-03"],
        }
    ]
}
NEW_ARCHIVE = NEW_FILES | {
    "Positions.csv": NEW_FILES["Positions.csv"].replace(
        "Modèles dbt", "Modèles dbt et PySpark"
    )
}
# The user's own words, in French in both languages.
OWN_WORDS = [
    "Tableaux de bord pour 3 équipes",
    "Tableaux de bord pour 5 équipes",
    "suivi-des-ventes",
    "Modèles dbt et PySpark",
    "Création de modèles dbt",
]


def written(language: str, files: dict[str, str] = PREVIOUS_FILES) -> None:
    """The profile of the previous archive, in the current folder."""
    archive = make_archive(ARCHIVE_FOLDER / PREVIOUS_NAME, files)
    assert run(init_profile.main, "--language", language)[0] == 0
    answers = json.loads(
        (FIXTURES / "onboarding_answers_fictif.json").read_text("utf-8")
    )
    answers["interface_language"] = language
    ANSWERS_PATH.write_text(json.dumps(answers), encoding="utf-8")
    AI_TEXTS_PATH.unlink(missing_ok=True)
    code, shown = run(write_profile.main)
    assert code == 0, shown
    archive.unlink()


def update() -> dict[str, str]:
    """Every command of the skill, in order, with what each one shows."""
    make_archive(ARCHIVE_FOLDER / NEW_NAME, NEW_ARCHIVE)
    shown = {}
    _, shown["update-profil"] = run(update_profile.main)
    shown["report before"] = UPDATE_REPORT_PATH.read_text(encoding="utf-8")
    AI_TEXTS_PATH.write_text(json.dumps(AI_TEXTS), encoding="utf-8")
    _, shown["check-texts"] = run(text_checks.main, "--update", "--final")
    code, shown["--apply"] = run(update_profile.main, "--apply")
    assert code == 0, shown["--apply"]
    shown["report after"] = UPDATE_REPORT_PATH.read_text(encoding="utf-8")
    return shown


@pytest.fixture
def folder(tmp_path, monkeypatch):
    def enter(name: str) -> Path:
        path = tmp_path / name
        path.mkdir()
        monkeypatch.chdir(path)
        return path

    return enter


def assert_english(shown: dict[str, str]) -> None:
    for name, text in shown.items():
        for word in OWN_WORDS:
            text = text.replace(word, "")
        # The suggestions show both languages of the profile.
        text = re.sub(r"^ *- FR: .*$", "", text, flags=re.MULTILINE)
        assert not FRENCH.search(text), f"{name}: {FRENCH.search(text)}\n{text}"


def profile() -> dict:
    """The whole profile, without the language and the dates of its files."""
    content, warnings = read_profile()
    assert warnings == []
    del content["front_matter"]
    return content


def test_the_update_only_speaks_english(folder):
    folder("en")
    written("en")
    shown = update()
    assert_english(shown)
    assert "to change if you want" in shown["report after"]
    assert "Skill(s) found in the texts and added: PySpark" in shown["--apply"]
    assert "could not be added" not in shown["report after"]


def test_the_same_entries_are_added_in_both_languages(folder):
    profiles = []
    for language in ("fr", "en"):
        folder(language)
        written(language)
        update()
        profiles.append(profile())
    assert profiles[0] == profiles[1]
    assert "autre-sa-2027-03" in [item["id"] for item in profiles[0]["experiences"]]
    assert {"dbt", "PySpark"} <= {item["skill_fr"] for item in profiles[0]["skills"]}


@pytest.mark.parametrize("language", ["fr", "en"])
def test_no_existing_line_changes(folder, language):
    folder(language)
    written(language)
    before = {path: path.read_text(encoding="utf-8") for path in PROFILE_FILES}
    update()
    for path, text in before.items():
        remaining = iter(path.read_text(encoding="utf-8").split("\n"))
        for line in text.split("\n"):
            if not line.startswith(("archive_date:", "reviewed:")):
                assert line in ("N/A",) or line in remaining, f"{path}: {line}"


def test_a_new_entry_has_the_labels_of_the_file(folder):
    folder("en")
    written("en")
    update()
    text = EXPERIENCES_PATH.read_text(encoding="utf-8")
    entry = text.split("### autre-sa-2027-03")[1].split("### ")[0]
    assert "- Visible: yes" in entry
    assert "Visible : oui" not in text
    assert_english({"entry": entry})
    (row,) = re.findall(r"^\| dbt \|.*$", PROFIL_PATH.read_text("utf-8"), re.MULTILINE)
    assert "| no <!--" in row


@pytest.mark.parametrize("language", ["fr", "en"])
def test_the_first_entry_replaces_the_line_that_says_nothing(folder, language):
    folder(language)
    header = PREVIOUS_FILES["Positions.csv"].split("\n")[0] + "\n"
    written(language, PREVIOUS_FILES | {"Positions.csv": header})
    empty = getattr(LABELS["no_experience"], language)
    assert empty in EXPERIENCES_PATH.read_text(encoding="utf-8")
    update()
    text = EXPERIENCES_PATH.read_text(encoding="utf-8")
    assert empty not in text
    assert "### autre-sa-2027-03" in text


def test_a_profile_changed_to_english_can_be_updated(folder):
    """The language is changed after the onboarding, then a new archive comes."""
    folder("switched")
    written("fr")
    language_switch.switch_language("en")
    shown = update()
    assert_english(shown)
    switched = profile()
    folder("en")
    written("en")
    update()
    assert switched == profile()


def test_a_section_title_left_in_french_is_found(folder):
    """A title written back in French by hand never blocks the update."""
    folder("en")
    written("en")
    french, english = LABELS["skills"].versions()
    text = PROFIL_PATH.read_text(encoding="utf-8")
    assert f"## {english}" in text
    PROFIL_PATH.write_text(
        text.replace(f"## {english}", f"## {french}"), encoding="utf-8"
    )
    assert "could not be added" not in update()["report after"]
    assert "| dbt |" in PROFIL_PATH.read_text(encoding="utf-8")


def test_a_renamed_section_is_explained_in_english(folder):
    folder("en")
    written("en")
    text = PROFIL_PATH.read_text(encoding="utf-8")
    text = text.replace(f"## {LABELS['skills'].en}", "## My tools")
    PROFIL_PATH.write_text(text, encoding="utf-8")
    shown = update()
    assert_english(shown)
    assert "Could not be added automatically" in shown["report after"]
    assert "to place yourself" in shown["--apply"]


@pytest.mark.parametrize("problem", ["no archive", "older", "same", "no snapshot"])
def test_the_problems_are_told_in_english(folder, problem):
    folder("en")
    written("en")
    if problem == "older":
        older = "Complete_LinkedInDataExport_08-30-2026.zip"
        make_archive(ARCHIVE_FOLDER / older, PREVIOUS_FILES)
    elif problem != "no archive":
        make_archive(ARCHIVE_FOLDER / PREVIOUS_NAME, PREVIOUS_FILES)
    if problem == "no snapshot":
        update_profile.SNAPSHOT_PATH.unlink()
    _, shown = run(update_profile.main)
    assert_english({problem: shown})
    _, shown = run(update_profile.main, "--apply")
    assert_english({"--apply": shown})


@pytest.mark.parametrize(
    ("french", "english"),
    [
        ("déjà à jour", "already up to date"),
        ("Rien n'a changé", "Nothing has changed"),
        ("nouveauté(s)", " new"),
        ("Textes à rédiger", "Texts to write"),
        ("Aucune archive trouvée", "No archive found"),
        ("Postes visés", "Target roles"),
        ("Textes à reprendre", "Texts to fix"),
        ("Bloquant", "Blocking"),
        ("Chiffres à vérifier à la relecture", "Figures to check during the review"),
        ("Ajouté automatiquement", "Added automatically"),
    ],
)
def test_the_skill_knows_the_messages_in_both_languages(french, english):
    code = "".join(
        (ROOT / "src/job_application_agent" / name).read_text(encoding="utf-8")
        for name in (
            "init_profile.py",
            "labels.py",
            "text_checks.py",
            "update_profile.py",
        )
    )
    for text in (french, english):
        assert text.strip() in SKILL
        assert text in code
