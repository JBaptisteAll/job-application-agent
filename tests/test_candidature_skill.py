"""The `/candidature` skill stays in line with the code (issues #29 and #28)."""

import json
import re
from pathlib import Path

from test_cv_content import ANALYSIS
from test_cv_content import PROFILE as FULL_PROFILE
from test_letter_content import OFFER as FULL_OFFER

from job_application_agent.cv_content import (
    MAX_CATEGORY_LENGTH,
    MAX_PROFILE_LENGTH,
    MAX_SYNTHESIS_LENGTH,
    build_cv,
)
from job_application_agent.letter_content import build_letter
from job_application_agent.letter_rules import DEFAULT_RULES_PATHS, parse_rules
from job_application_agent.offer_analysis import DISCARD_REASONS
from job_application_agent.offer_facts import KEYS, OFFER_CONTRACTS, check_offer_facts
from job_application_agent.paths import OFFER_URL_PATH

ROOT = Path(__file__).parents[1]
SKILL = (ROOT / ".claude/skills/candidature/SKILL.md").read_text(encoding="utf-8")
DOCUMENTS = (ROOT / ".claude/skills/candidature/documents.md").read_text(
    encoding="utf-8"
)
READING = (ROOT / ".claude/skills/shared/offer-reading.md").read_text(encoding="utf-8")
REVIEWER = (ROOT / ".claude/agents/relecteur-candidature.md").read_text(
    encoding="utf-8"
)
COMMANDS = ["read-profile", "fetch-offer", "analyse-offer", "decide-offer"]
COMMANDS += ["letter-guide", "generate-documents", "export-pdf"]

# The fictional offer and profile that match the example of the skill.
OFFER = """\
Data Analyst, Exemple SA. Poste basé à Lyon, 2 jours de télétravail par semaine.
CDI. 3 à 5 ans d'expérience en data. SQL. Snowflake ou BigQuery : un plus.
Bac+5 ou expérience équivalente. Anglais courant.
Salaire : entre 40 000 € et 45 000 € brut par an.
Vous travaillez en lien avec les équipes métier.
"""
PROFILE = {
    "search": {"search_zones": [{"zone": "Lyon et alentours", "cv_location": "Lyon"}]},
    "skills": [{"skill_fr": "SQL", "skill_en": "SQL"}],
    "languages": [{"language": "Anglais"}],
    "experiences": [{"id": "exemple-sa-2024-03"}, {"id": "hotel-exemple-2018-05"}],
    "projects": [{"id": "suivi-des-ventes", "full_text": "Ventes de 12 magasins"}],
}


def test_the_example_of_the_reading_rules_passes_the_checks():
    example = re.search(r"```json\n(.*?)```", READING, re.DOTALL)
    assert example
    assert check_offer_facts(json.loads(example[1]), PROFILE, OFFER) == []


def test_the_skill_names_every_fixed_value():
    for value in OFFER_CONTRACTS:
        assert f"`{value}`" in READING
    for value in DISCARD_REASONS:
        assert f"`{value}`" in SKILL


def test_the_reading_rules_are_written_in_one_place():
    # The skill and the measure of the readings follow the same rules (#32).
    assert "(../shared/offer-reading.md)" in SKILL
    for key in KEYS:
        assert f"`{key}`" in READING
    assert "`profile_skill`: " not in SKILL


def test_the_commands_are_allowed_and_exist():
    settings = (ROOT / ".claude/settings.json").read_text(encoding="utf-8")
    allowed = json.loads(settings)["permissions"]["allow"]
    scripts = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    for command in COMMANDS:
        assert f"\n{command} = " in scripts
        for shell in ("Bash", "PowerShell"):
            assert f"{shell}(uv run {command} *)" in allowed
            assert f"{shell}(uv run {command} *)" in SKILL


def test_the_user_accepts_each_link_before_it_is_opened():
    # An `ask` rule comes before `Edit(user_data/work/**)` of `allow` (#103).
    settings = (ROOT / ".claude/settings.json").read_text(encoding="utf-8")
    ask = json.loads(settings)["permissions"]["ask"]
    assert f"Edit({OFFER_URL_PATH.as_posix()})" in ask
    assert f"`{OFFER_URL_PATH.as_posix()}`" in SKILL


def test_every_command_of_the_second_part_is_allowed():
    named = set(re.findall(r"uv run ([a-z-]+)", DOCUMENTS))
    assert named <= set(COMMANDS)


def test_the_example_of_the_documents_passes_the_checks():
    example = re.search(r"```json\n(.*?)```", DOCUMENTS, re.DOTALL)
    texts = json.loads(example[1])
    analysis = ANALYSIS | {"company": "Exemple Voyages"}
    cv = build_cv(texts["cv"], FULL_PROFILE, analysis)
    assert cv.problems == []
    rules = parse_rules(DEFAULT_RULES_PATHS["fr"].read_text(encoding="utf-8"))
    letter = build_letter(
        texts["letter"], cv.content, FULL_PROFILE, analysis, FULL_OFFER, rules
    )
    assert letter.problems == []
    assert letter.alerts == []


def test_the_limits_given_to_the_ai_are_the_ones_of_the_code():
    for limit, code in (
        (575, MAX_PROFILE_LENGTH),
        (460, MAX_SYNTHESIS_LENGTH),
        (40, MAX_CATEGORY_LENGTH),
    ):
        assert f"{limit} characters at most" in DOCUMENTS
        assert limit <= code


def test_the_second_reading_can_only_read():
    assert "\nname: relecteur-candidature\n" in REVIEWER
    assert "\ntools: Read\n" in REVIEWER
    assert "`relecteur-candidature`" in DOCUMENTS
    assert "Agent(relecteur-candidature)" in SKILL
