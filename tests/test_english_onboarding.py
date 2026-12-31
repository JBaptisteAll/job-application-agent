"""The `/init-profil` commands in English, for the fictional profile (issue #55).

The same export and the same choices, once in French and once in English, must
give the same profile to the next steps: the interface language only changes
what the user reads. No AI is called.
"""

import contextlib
import io
import json
import re
import shutil
from pathlib import Path

import pytest

from job_application_agent import (
    fictional_archive,
    init_profile,
    onboarding_answers,
    style_sources,
    text_checks,
    write_profile,
)
from job_application_agent.paths import (
    AI_TEXTS_PATH,
    ANSWERS_PATH,
    EXPERIENCES_PATH,
    PROFIL_PATH,
    PROJECTS_PATH,
    QUESTIONS_PATH,
)
from job_application_agent.read_profile import read_profile

ROOT = Path(__file__).parents[1]
TEXTS = ROOT / "tests" / "fixtures" / "camille"
SKILL = (ROOT / ".claude/skills/init-profil/SKILL.md").read_text(encoding="utf-8")

# The same choices as in `tests/fixtures/camille`, given in English.
ENGLISH_ANSWERS = {
    "contract_types": ["permanent"],
    "remote": "Hybrid.",
    "availability": "immediate",
    "not_wanted": "nothing",
    "github_url": "do not show",
    "misc": [{"type": "interest", "text_en": "Running"}],
}
PORTRAIT_NAMES = {
    "Ton et registre": "Tone and register",
    "Phrases et rythme": "Sentences and rhythm",
    "Vocabulaire": "Vocabulary",
    "Structure d'une lettre": "Structure of a letter",
    "À éviter": "To avoid",
}


def run(main, *arguments) -> tuple[int, str]:
    output = io.StringIO()
    with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
        code = main(list(arguments))
    return code, output.getvalue()


def onboarding(root: Path, language: str) -> dict[str, str]:
    """Every command of the skill, in order, with what each one shows."""
    source = fictional_archive.SOURCE_PATH
    source.parent.mkdir(parents=True)
    shutil.copy(ROOT / source, source)
    run(fictional_archive.main)

    answers = json.loads((TEXTS / "onboarding_answers.json").read_text("utf-8"))
    ai = json.loads((TEXTS / "ai_texts.json").read_text("utf-8"))
    if language == "en":
        answers |= ENGLISH_ANSWERS
        ai["misc_fr"] = ["Course à pied"]
        del ai["misc_en"]
        for french, english in PORTRAIT_NAMES.items():
            ai["style_portrait"] = ai["style_portrait"].replace(french, english)

    shown = {}
    for name, main, arguments in (
        ("init-profil", init_profile.main, ["--language", language]),
        ("check-answers", onboarding_answers.main, []),
        ("style-sources", style_sources.main, []),
        ("check-texts", text_checks.main, []),
        ("write-profile", write_profile.main, []),
    ):
        code, shown[name] = run(main, *arguments)
        assert code == 0, shown[name]
        if name == "init-profil":
            ANSWERS_PATH.write_text(json.dumps(answers), encoding="utf-8")
            AI_TEXTS_PATH.write_text(json.dumps(ai), encoding="utf-8")
    return shown


@pytest.fixture
def folder(tmp_path, monkeypatch):
    def enter(name: str) -> Path:
        path = tmp_path / name
        path.mkdir()
        monkeypatch.chdir(path)
        return path

    return enter


# The user's own words, in French in both runs.
OWN_WORDS = ["Île-de-France", "École Exemple", "Course à pied"]
FRENCH = re.compile(r"[éèêàçùôîÀÉ«]|\b(le|la|les|des|du|une|dans|pour|avec|est|ton)\b")


def test_the_commands_only_speak_english(folder):
    folder("en")
    shown = onboarding(Path(), "en")
    questions = json.loads(QUESTIONS_PATH.read_text(encoding="utf-8"))
    texts = [*shown.values(), questions["intro"]]
    texts += [item["text"] for item in questions["questions"]]
    texts += [item.get("follow_up", "") for item in questions["questions"]]
    assert len(questions["questions"]) >= 12
    archive = json.loads(Path("user_data/work/profile_data.json").read_text("utf-8"))
    own = [*OWN_WORDS, archive["identity"]["location"]["value"]]
    own += [
        entry[key]["value"]
        for entry in archive["education"]
        for key in ("school", "degree")
        if entry[key]["value"]
    ]
    for text in texts:
        for word in sorted(own, key=len, reverse=True):
            text = text.replace(word, "")
        text = text.replace("Auvergne-Rhône-Alpes", "")
        assert not FRENCH.search(text), text


def test_the_profile_is_the_same_for_the_next_steps(folder):
    folder("fr")
    onboarding(Path(), "fr")
    french, _ = read_profile()
    folder("en")
    onboarding(Path(), "en")
    english, warnings = read_profile()
    assert "- Target roles: " in PROFIL_PATH.read_text(encoding="utf-8")
    assert "**Full text**" in EXPERIENCES_PATH.read_text(encoding="utf-8")
    assert "**About this file**" in PROJECTS_PATH.read_text(encoding="utf-8")

    assert {
        item["interface_language"] for item in english["front_matter"].values()
    } == {"en"}
    for profile in (french, english):
        del profile["front_matter"]
        # The portrait is written in the interface language.
        assert profile["style"].pop("style_portrait")
    assert english == french
    assert [item for item in warnings if not item.missing_figure] == []


def test_a_wrong_answer_is_asked_again_in_english(folder):
    folder("en")
    QUESTIONS_PATH.parent.mkdir(parents=True)
    QUESTIONS_PATH.write_text('{"interface_language": "en"}', encoding="utf-8")
    ANSWERS_PATH.write_text('{"remote": "sometimes"}', encoding="utf-8")
    code, shown = run(onboarding_answers.main)
    assert code == 1
    assert shown.startswith(
        "Answers to ask again (once only):\n- Question 4 (remote): "
    )
    assert "on site, hybrid, full remote, no preference" in shown


# --- The skill ----------------------------------------------------------------


def test_the_language_is_asked_before_any_command():
    start = SKILL.split("## Step 0")[1].split("## Step 1")[0]
    question = start.index("Which language do you want to use the tool in?")
    assert question < start.index("uv run")
    assert "`uv run init-profil --language <language>`" in start


@pytest.mark.parametrize(
    ("french", "english"),
    [
        ("Aucune archive trouvée", "No archive found"),
        ("Réponses à redemander", "Answers to ask again"),
        ("À compléter plus tard", "To complete later"),
        ("Textes à reprendre", "Texts to fix"),
        ("Bloquant", "Blocking"),
        ("Chiffres à vérifier à la relecture", "Figures to check during the review"),
    ],
)
def test_the_skill_knows_the_messages_in_both_languages(french, english):
    modules = [
        (ROOT / "src/job_application_agent" / name).read_text(encoding="utf-8")
        for name in ("init_profile.py", "onboarding_answers.py", "text_checks.py")
    ]
    for text in (french, english):
        assert text in SKILL
        assert any(text in module for module in modules)


@pytest.mark.parametrize("name", PORTRAIT_NAMES.items())
def test_the_sections_of_the_portrait_are_the_ones_checked(name):
    rules = (ROOT / ".claude/skills/shared/writing-rules.md").read_text("utf-8")
    assert name in [section.versions() for section in text_checks.PORTRAIT_SECTIONS]
    assert all(f"**{version}**" in rules for version in name)
