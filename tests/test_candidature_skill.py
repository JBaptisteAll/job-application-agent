"""The `/candidature` skill stays in line with the code (issue #29)."""

import json
import re
from pathlib import Path

from job_application_agent.offer_analysis import DISCARD_REASONS
from job_application_agent.offer_facts import OFFER_CONTRACTS, check_offer_facts

ROOT = Path(__file__).parents[1]
SKILL = (ROOT / ".claude/skills/candidature/SKILL.md").read_text(encoding="utf-8")
COMMANDS = ["read-profile", "fetch-offer", "analyse-offer", "decide-offer"]

# The fictional offer and profile that match the example of the skill.
OFFER = """\
Data Analyst, Exemple SA. Poste basé à Lyon, 2 jours de télétravail par semaine.
CDI. 3 à 5 ans d'expérience en data. SQL. Snowflake ou BigQuery : un plus.
Bac+5 ou expérience équivalente. Anglais courant.
Vous travaillez en lien avec les équipes métier.
"""
PROFILE = {
    "search": {"search_zones": [{"zone": "Lyon et alentours", "cv_location": "Lyon"}]},
    "skills": [{"skill_fr": "SQL", "skill_en": "SQL"}],
    "languages": [{"language": "Anglais"}],
    "experiences": [{"id": "exemple-sa-2024-03"}, {"id": "hotel-exemple-2018-05"}],
    "projects": [{"id": "suivi-des-ventes", "full_text": "Ventes de 12 magasins"}],
}


def test_the_example_of_the_skill_passes_the_checks():
    example = re.search(r"```json\n(.*?)```", SKILL, re.DOTALL)
    assert example
    assert check_offer_facts(json.loads(example[1]), PROFILE, OFFER) == []


def test_the_skill_names_every_fixed_value():
    for value in [*OFFER_CONTRACTS, *DISCARD_REASONS]:
        assert f"`{value}`" in SKILL


def test_the_commands_are_allowed_and_exist():
    settings = (ROOT / ".claude/settings.json").read_text(encoding="utf-8")
    allowed = json.loads(settings)["permissions"]["allow"]
    scripts = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    for command in COMMANDS:
        assert f"\n{command} = " in scripts
        for shell in ("Bash", "PowerShell"):
            assert f"{shell}(uv run {command} *)" in allowed
            assert f"{shell}(uv run {command} *)" in SKILL
