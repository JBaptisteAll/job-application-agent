"""Tests for the archive reader. No real archive is ever used."""

import zipfile
from pathlib import Path

import pytest

from job_application_agent.archive import (
    ALLOWED_FILES,
    find_member,
    read_archive,
    read_member,
)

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


# --- Reading CSV content ---------------------------------------------------

CONNECTIONS_WITH_NOTES = """Notes:
"When exporting your connection data, some email addresses may be missing,
depending on each connection's settings."

First Name,Last Name,URL,Email Address,Company,Position,Connected On
Camille,Martin,https://www.linkedin.com/in/camille-martin,,Acme,Data Analyst,15 Nov 2026
"""


def make_archive(tmp_path: Path, files: dict[str, str]) -> Path:
    """Build a fictional export .zip in a temporary folder."""
    zip_path = tmp_path / "Complete_LinkedInDataExport_01-01-2027.zip"
    with zipfile.ZipFile(zip_path, "w") as archive:
        for name, content in files.items():
            # LinkedIn files start with a byte order mark, like utf-8-sig.
            archive.writestr(name, content.encode("utf-8-sig"))
    return zip_path


def test_read_member_keeps_only_the_allowed_columns():
    text = "Name,Proficiency,Secret\nAnglais,Bilingue,hidden\n"
    assert read_member(text, ["Name", "Proficiency"]) == [
        {"Name": "Anglais", "Proficiency": "Bilingue"}
    ]


def test_read_member_gives_an_empty_string_for_a_missing_column():
    text = "Name\nAnglais\n"
    assert read_member(text, ["Name", "Proficiency"]) == [
        {"Name": "Anglais", "Proficiency": ""}
    ]


def test_read_member_accepts_a_column_alias():
    # Education.csv says "Start Date" where other files say "Started On".
    text = "Title,Start Date\nDashboard RH,Jan 2026\n"
    assert read_member(text, ["Title", "Started On"]) == [
        {"Title": "Dashboard RH", "Started On": "Jan 2026"}
    ]


def test_read_member_skips_the_notes_block():
    records = read_member(CONNECTIONS_WITH_NOTES, ALLOWED_FILES["Connections"])
    assert len(records) == 1
    assert records[0]["First Name"] == "Camille"
    assert records[0]["Company"] == "Acme"


def test_read_member_drops_empty_rows():
    text = "Number,Type\n06 00 00 00 00,Mobile\n,\n"
    assert read_member(text, ["Number", "Type"]) == [
        {"Number": "06 00 00 00 00", "Type": "Mobile"}
    ]


def test_read_member_handles_a_short_row():
    text = "Name,Proficiency\nAnglais\n"
    assert read_member(text, ["Name", "Proficiency"]) == [
        {"Name": "Anglais", "Proficiency": ""}
    ]


def test_read_member_returns_nothing_without_a_known_header():
    assert read_member("Foo,Bar\n1,2\n", ["Name"]) == []


# --- Reading the whole archive -----------------------------------------------


def test_read_archive_returns_every_allowed_key(tmp_path):
    zip_path = make_archive(tmp_path, {"Skills.csv": "Name\nPython\nSQL\n"})
    result = read_archive(zip_path)
    assert set(result) == set(ALLOWED_FILES)
    assert result["Skills"] == [{"Name": "Python"}, {"Name": "SQL"}]


def test_read_archive_gives_an_empty_list_for_a_missing_file(tmp_path):
    zip_path = make_archive(tmp_path, {"Skills.csv": "Name\nPython\n"})
    assert read_archive(zip_path)["Positions"] == []


def test_read_archive_never_opens_files_outside_the_allowlist(tmp_path, monkeypatch):
    zip_path = make_archive(
        tmp_path,
        {
            "Skills.csv": "Name\nPython\n",
            "messages.csv": "FROM,CONTENT\nCamille,Private text\n",
            "SearchQueries.csv": "Time,Search Query\n2026,secret\n",
        },
    )
    opened = []
    original_open = zipfile.ZipFile.open

    def spy_open(self, name, *args, **kwargs):
        opened.append(name if isinstance(name, str) else name.filename)
        return original_open(self, name, *args, **kwargs)

    monkeypatch.setattr(zipfile.ZipFile, "open", spy_open)
    read_archive(zip_path)
    assert opened == ["Skills.csv"]


def test_read_archive_does_not_extract_anything(tmp_path):
    zip_path = make_archive(tmp_path, {"Skills.csv": "Name\nPython\n"})
    read_archive(zip_path)
    assert list(tmp_path.iterdir()) == [zip_path]
