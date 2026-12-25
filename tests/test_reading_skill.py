"""The `/test-lecture` skill stays in line with the code (issue #32)."""

import json
import re
import tomllib
from pathlib import Path

from job_application_agent.offer_readings import (
    EXPECTED_NAME,
    GOOD_SHARE,
    MAX_SPREAD,
    READINGS,
    SETS,
    load_expected,
)

ROOT = Path(__file__).parents[1]
RULES = ".claude/skills/shared/offer-reading.md"
SKILL = (ROOT / ".claude/skills/test-lecture/SKILL.md").read_text(encoding="utf-8")
READER = (ROOT / ".claude/agents/lecteur-offre.md").read_text(encoding="utf-8")
DOC = (ROOT / "docs/offer-readings.md").read_text(encoding="utf-8")


def test_the_commands_are_allowed_and_exist():
    settings = (ROOT / ".claude/settings.json").read_text(encoding="utf-8")
    allowed = json.loads(settings)["permissions"]["allow"]
    scripts = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    named = set(re.findall(r"`uv run ([a-z-]+)", SKILL))
    assert named == {"read-profile", "offer-readings"}
    for command in named:
        assert command in scripts["project"]["scripts"]
        for shell in ("Bash", "PowerShell"):
            assert f"{shell}(uv run {command} *)" in allowed
            assert f"{shell}(uv run {command} *)" in SKILL
    assert "Agent(lecteur-offre)" in allowed
    assert "Agent(lecteur-offre)" in SKILL


def test_the_skill_names_each_action_and_each_set():
    for action in ("prepare", "check", "compare"):
        assert f"`uv run offer-readings {action} <set>`" in SKILL
    for name in SETS:
        assert f"- `{name}`:" in SKILL


def test_the_reader_follows_the_rules_of_candidature_and_not_the_answers():
    assert "\nname: lecteur-offre\n" in READER
    assert "\ntools: Read, Write\n" in READER
    # Another model than the one of the session would measure something else.
    assert "\nmodel: inherit\n" in READER
    assert (ROOT / RULES).is_file()
    assert f"`{RULES}`" in READER
    assert f"never an `{EXPECTED_NAME}`" in READER


def test_the_numbers_of_the_doc_are_the_ones_of_the_code():
    assert READINGS == 3
    assert f"at least {GOOD_SHARE * 10:g} skills out of 10" in DOC
    assert f"at most {MAX_SPREAD} points" in DOC


def test_the_example_of_the_doc_is_valid(tmp_path):
    path = tmp_path / EXPECTED_NAME
    example = re.search(r"```toml\n(.*?)```", DOC, re.DOTALL)
    path.write_text(example[1], encoding="utf-8")
    skills, tolerated = load_expected(path, "SQL. Snowflake ou BigQuery. Logging.")
    assert len(skills) == 2
    assert tolerated == ["logging"]
