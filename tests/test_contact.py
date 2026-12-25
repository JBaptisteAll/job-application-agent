"""Tests for the contact details kept away from the AI (issue #103).

Every value is fictional.
"""

import json
from pathlib import Path

import pytest

from job_application_agent.contact import hide_contact, restore_contact, split_contact
from job_application_agent.paths import ARCHIVE_CONTACT_PATH, CONTACT_PATH

ROOT = Path(__file__).parents[1]
FIXTURES = ROOT / "tests" / "fixtures"
PROFILE = {
    "identity": {
        "first_name": "Camille",
        "email": "camille.martin@example.com",
        "phone": "06 00 00 00 00",
        "github_url": "https://github.com/exemple",
    },
    "skills": ["SQL"],
}


def test_only_the_phone_and_the_email_are_taken_out():
    without_contact, contact = split_contact(PROFILE)
    assert contact == {
        "email": "camille.martin@example.com",
        "phone": "06 00 00 00 00",
    }
    assert without_contact == {
        "identity": {
            "first_name": "Camille",
            "github_url": "https://github.com/exemple",
        },
        "skills": ["SQL"],
    }


@pytest.mark.parametrize("archive", [False, True])
def test_the_profile_is_whole_again(archive):
    profile = PROFILE
    if archive:
        text = (FIXTURES / "profile_data_fictif.json").read_text(encoding="utf-8")
        profile = json.loads(text)
    before = json.dumps(profile)
    assert restore_contact(*split_contact(profile)) == profile
    assert json.dumps(profile) == before


@pytest.mark.parametrize(
    ("text", "shown"),
    [
        ("Mail camille.martin@example.com", "Mail [email]"),
        ("« c@example.com »", "« [email] »"),
        ("Tel : 06 00 00 00 00", "Tel : [téléphone]"),
        ("Tel : +33 (0)6.00.00.00.00", "Tel : [téléphone]"),
        ("Tel : 0600000000", "Tel : [téléphone]"),
        ("Début : 2024-03 - 2025-02", "Début : 2024-03 - 2025-02"),
        ("250 villes, 1 250 prévisions", "250 villes, 1 250 prévisions"),
    ],
)
def test_contact_details_are_hidden_in_the_messages(text, shown):
    assert hide_contact(text) == shown


def test_claude_cannot_read_the_contact_files():
    settings = (ROOT / ".claude/settings.json").read_text(encoding="utf-8")
    deny = json.loads(settings)["permissions"]["deny"]
    for path in (CONTACT_PATH, ARCHIVE_CONTACT_PATH):
        assert f"Read({path.as_posix()})" in deny
