"""Tests for the archive reader. No real archive is ever used."""

from pathlib import Path

import pytest

from job_application_agent.archive import ALLOWED_FILES, find_member

SPEC = Path(__file__).parents[1] / "docs" / "archive-files.md"


@pytest.mark.parametrize(
    "name",
    ["Positions.csv", "positions.csv", "POSITIONS.CSV", "Positions_123456.csv"],
)
def test_find_member_matches_flexible_names(name):
    assert find_member(["Skills.csv", name], "Positions") == name


def test_find_member_returns_none_when_file_is_missing():
    assert find_member(["Skills.csv", "Profile.csv"], "Positions") is None


def test_find_member_ignores_files_with_a_longer_name():
    # "Profile Summary.csv" must not be taken for "Profile.csv".
    assert find_member(["Profile Summary.csv"], "Profile") is None


def test_find_member_ignores_a_non_numeric_suffix():
    assert find_member(["Positions_old.csv"], "Positions") is None


def test_find_member_ignores_subfolders():
    assert find_member(["Jobs/Positions.csv"], "Positions") is None


def test_private_files_are_not_in_the_allowlist():
    for private in ["messages", "SearchQueries", "Logins", "Private_identity_asset"]:
        assert all(name.lower() != private.lower() for name in ALLOWED_FILES)


def test_allowlist_matches_the_specification():
    # Every allowed file must be documented in docs/archive-files.md.
    spec = SPEC.read_text(encoding="utf-8")
    for name in ALLOWED_FILES:
        assert f"`{name}.csv`" in spec
