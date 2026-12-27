"""The skills show their messages where the user can read them (issue #123).

They also say what is left out of the CV because of a missing figure (#127).

Claude Code replaces the text written between two commands with a summary.
These tests keep the rules that avoid it: they do not prove that an AI follows
them, only the trial of `docs/fictional-profile.md` can show it.
"""

import re
from pathlib import Path

import pytest

from job_application_agent.read_profile import left_out_message

SKILLS = Path(__file__).parents[1] / ".claude" / "skills"
INIT = (SKILLS / "init-profil/SKILL.md").read_text(encoding="utf-8")
CANDIDATURE = (SKILLS / "candidature/SKILL.md").read_text(encoding="utf-8")
DOCUMENTS = (SKILLS / "candidature/documents.md").read_text(encoding="utf-8")
WRITING = (SKILLS / "shared/writing-rules.md").read_text(encoding="utf-8")
UPDATE = (SKILLS / "update-profil/SKILL.md").read_text(encoding="utf-8")


def step(skill: str, number: int) -> str:
    """The text of one step, up to the next title."""
    return re.split(rf"^## Step {number}: ", skill, flags=re.MULTILINE)[1].split(
        "\n## "
    )[0]


@pytest.mark.parametrize("skill", [INIT, CANDIDATURE, UPDATE])
def test_each_skill_holds_the_common_rules(skill):
    assert "**What matters goes in the last message of a turn**" in skill
    assert "**Write files with the Write or Edit tool only**" in skill
    assert "prepare a script, even in a temporary folder" in skill


@pytest.mark.parametrize("skill", [INIT, CANDIDATURE + DOCUMENTS, UPDATE])
def test_the_steps_follow_each_other(skill):
    numbers = [
        int(number) for number in re.findall(r"^## Step (\d+): ", skill, re.MULTILINE)
    ]
    assert numbers == list(range(numbers[0], numbers[0] + len(numbers)))


def test_the_user_confirms_the_answers_before_the_texts_are_written():
    assert "uv run style-sources" in step(INIT, 7)
    summary = step(INIT, 8)
    assert "Tout est juste ?" in summary
    assert "Then wait for the answer." in summary
    # No command after the message: it would be summarized.
    assert "uv run" not in summary
    assert "ai_texts.json" in step(INIT, 9)


def test_an_offer_is_never_given_with_the_command():
    assert 'argument-hint: "[folder of an application already analysed]"' in CANDIDATURE
    offer = step(CANDIDATURE, 2)
    assert "An offer is never given with the command" in offer
    assert offer.index("**1/2 :**") < offer.index("2/2 :")


def test_an_application_starts_with_clean_work_files():
    start = step(CANDIDATURE, 1)
    assert "$ARGUMENTS" in start
    assert '`uv run read-profile --resume "<folder>"`' in start
    assert "`uv run read-profile --new-application`" in start
    # Later runs never clear the work in progress.
    later = CANDIDATURE.split("## Step 2: ")[1] + DOCUMENTS
    assert "uv run read-profile" in later
    assert "--new-application" not in later
    assert "--resume" not in later


@pytest.mark.parametrize(
    "line", ["Textes : aucun", "Textes : brouillon", "Textes : dernière version"]
)
def test_the_skill_knows_what_resume_prints(line):
    assert f"`{line}" in step(CANDIDATURE, 2)


def test_the_file_of_the_letter_rules_is_named_at_the_end():
    assert "remember it for the message of step 12" in step(DOCUMENTS, 8)
    assert "regles_lettre.md" in step(DOCUMENTS, 12)


def test_a_missing_figure_never_costs_a_point_that_stands_without_it():
    assert "**`[CHIFFRE ?]` is rare.**" in WRITING
    # One example of each case: the amount of a result, and a simple count.
    assert "« Réduit le temps de reporting de `[CHIFFRE ?]` heures" in WRITING
    assert "never « Contrôlé la qualité de `[CHIFFRE ?]` fichiers »" in WRITING
    # The former rules asked for it as soon as a figure could help.
    assert "stronger but is missing, write `[CHIFFRE ?]`" not in WRITING
    assert "or add `[CHIFFRE ?]`" not in WRITING


def test_the_onboarding_ends_with_the_useful_figures():
    review = step(INIT, 12)
    assert "**5 points at most**" in review
    assert "si tu ne connais pas le chiffre, ne change rien" in review
    assert "**Never propose a figure**" in review
    # No command after the message: it would be summarized.
    assert "uv run" not in review


def test_the_points_left_out_are_shown_before_the_first_question():
    heading = left_out_message([]).splitlines()[0].removesuffix(" :")
    assert f"`{heading}`" in step(CANDIDATURE, 1)
    assert "above the question of step 2" in step(CANDIDATURE, 1)


def test_a_point_left_out_is_never_called_missing():
    name = "`Écarté de tes CV`"
    assert "**A point left out is not a missing point.**" in CANDIDATURE
    assert name in CANDIDATURE.split("## Step 1")[0]
    assert name in step(DOCUMENTS, 12)
