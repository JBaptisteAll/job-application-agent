"""Tests for the profile structure, built from a fictional archive only."""

import json
import zipfile
from pathlib import Path

from job_application_agent.archive import ALLOWED_FILES, read_archive
from job_application_agent.profile_data import (
    archive_date_from_name,
    build_profile_data,
)


def empty_archive() -> dict[str, list[dict[str, str]]]:
    """Return the result of `read_archive` for an archive with no file."""
    return {name: [] for name in ALLOWED_FILES}


def fictional_archive() -> dict[str, list[dict[str, str]]]:
    archive = empty_archive()
    archive["Profile"] = [
        {
            "First Name": "Camille",
            "Last Name": "Martin",
            "Headline": "Data Analyst | SQL &amp; Python",
            "Summary": "Analyste orientée métier.",
            "Geo Location": "Lyon, Auvergne-Rhône-Alpes, France",
            "Websites": "[PORTFOLIO:https://camille.example.com]",
        }
    ]
    archive["Email Addresses"] = [
        {"Email Address": "old@example.com", "Primary": "No"},
        {"Email Address": "camille.martin@example.com", "Primary": "Yes"},
    ]
    archive["PhoneNumbers"] = [{"Number": "06 00 00 00 00", "Type": "Mobile"}]
    archive["Positions"] = [
        {
            "Company Name": "Ancienne SARL",
            "Title": "Assistante commerciale",
            "Description": "",
            "Location": "Lyon",
            "Started On": "Jan 2019",
            "Finished On": "Aug 2023",
        },
        {
            "Company Name": "Exemple SA",
            "Title": "Data Analyst",
            "Description": "Tableaux de bord  RH.",
            "Location": "Lyon",
            "Started On": "Mar 2024",
            "Finished On": "",
        },
    ]
    archive["Skills"] = [{"Name": "SQL"}, {"Name": "Python"}, {"Name": "Power BI"}]
    archive["Recommendations_Received"] = [{"Status": "HIDDEN"}, {"Status": "VISIBLE"}]
    return archive


def test_every_value_records_its_source():
    data = build_profile_data(fictional_archive())
    assert data["identity"]["first_name"] == {
        "value": "Camille",
        "source": {"file": "Profile.csv", "column": "First Name"},
    }
    assert data["experiences"][0]["title"]["source"] == {
        "file": "Positions.csv",
        "column": "Title",
    }


def test_values_are_cleaned():
    data = build_profile_data(fictional_archive())
    assert data["identity"]["headline"]["value"] == "Data Analyst | SQL & Python"
    assert data["experiences"][0]["description"]["value"] == "Tableaux de bord RH."


def test_dates_are_iso_and_an_empty_end_date_is_none():
    current = build_profile_data(fictional_archive())["experiences"][0]
    assert current["start"]["value"] == "2024-03"
    assert current["end"]["value"] is None


def test_an_empty_value_is_none_but_keeps_its_source():
    old = build_profile_data(fictional_archive())["experiences"][1]
    assert old["description"] == {
        "value": None,
        "source": {"file": "Positions.csv", "column": "Description"},
    }


def test_only_the_primary_email_is_kept():
    data = build_profile_data(fictional_archive())
    assert data["identity"]["email"]["value"] == "camille.martin@example.com"


def test_experiences_are_sorted_from_the_most_recent():
    data = build_profile_data(fictional_archive())
    companies = [item["company"]["value"] for item in data["experiences"]]
    assert companies == ["Exemple SA", "Ancienne SARL"]


def test_skills_keep_the_file_order():
    data = build_profile_data(fictional_archive())
    assert [skill["value"] for skill in data["skills"]] == ["SQL", "Python", "Power BI"]


def test_websites_are_split():
    data = build_profile_data(fictional_archive())
    site = data["identity"]["websites"][0]
    assert site["label"]["value"] == "PORTFOLIO"
    assert site["url"]["value"] == "https://camille.example.com"
    assert site["url"]["source"] == {"file": "Profile.csv", "column": "Websites"}


def test_references_on_request_when_one_recommendation_is_visible():
    data = build_profile_data(fictional_archive())
    assert data["references_on_request"]["value"] is True


def test_no_references_without_a_visible_recommendation():
    archive = fictional_archive()
    archive["Recommendations_Received"] = [{"Status": "HIDDEN"}]
    assert build_profile_data(archive)["references_on_request"]["value"] is False


def test_an_empty_archive_gives_none_and_empty_lists():
    data = build_profile_data(empty_archive())
    assert data["identity"]["first_name"]["value"] is None
    assert data["identity"]["email"]["value"] is None
    assert data["summary"]["value"] is None
    assert data["experiences"] == []
    assert data["skills"] == []
    assert data["references_on_request"]["value"] is False


def test_optional_feature_files_are_left_out():
    archive = fictional_archive()
    archive["Connections"] = [{"First Name": "Alex", "Company": "Acme"}]
    archive["Shares"] = [{"Date": "2026-11-10", "ShareCommentary": "Un post"}]
    text = json.dumps(build_profile_data(archive))
    assert "Acme" not in text
    assert "Un post" not in text


def test_output_can_be_serialized_to_json():
    data = build_profile_data(fictional_archive(), archive_date="2026-11-16")
    assert json.loads(json.dumps(data)) == data


def test_archive_date_from_name():
    path = Path("Complete_LinkedInDataExport_11-16-2026.zip")
    assert archive_date_from_name(path) == "2026-11-16"
    assert archive_date_from_name(Path("export.zip")) is None


def test_from_a_zip_to_the_profile(tmp_path):
    zip_path = tmp_path / "Complete_LinkedInDataExport_01-02-2027.zip"
    with zipfile.ZipFile(zip_path, "w") as archive:
        archive.writestr(
            "Profile.csv",
            "First Name,Last Name,Headline\nCamille,Martin,Data Analyst\n".encode(
                "utf-8-sig"
            ),
        )
        archive.writestr(
            "Education.csv",
            "School Name,Start Date,End Date\nUniversité Exemple,2018,2021\n".encode(
                "utf-8-sig"
            ),
        )
    data = build_profile_data(read_archive(zip_path), archive_date_from_name(zip_path))
    assert data["archive_date"] == "2027-01-02"
    assert data["identity"]["last_name"]["value"] == "Martin"
    assert data["education"][0]["start"] == {
        "value": "2018",
        "source": {"file": "Education.csv", "column": "Start Date"},
    }


def test_experiences_get_an_identifier_from_company_and_start():
    data = build_profile_data(fictional_archive())
    assert [item["id"] for item in data["experiences"]] == [
        "exemple-sa-2024-03",
        "ancienne-sarl-2019-01",
    ]


def test_projects_get_an_identifier_from_their_name():
    archive = empty_archive()
    archive["Projects"] = [
        {"Title": "📊 Suivi des ventes", "Description": "", "Url": ""},
        {"Title": "Suivi des ventes", "Description": "", "Url": ""},
    ]
    data = build_profile_data(archive)
    assert [item["id"] for item in data["projects"]] == [
        "suivi-des-ventes",
        "suivi-des-ventes-2",
    ]


def test_identifiers_are_the_same_on_every_run():
    first = build_profile_data(fictional_archive())
    second = build_profile_data(fictional_archive())
    assert [item["id"] for item in first["experiences"]] == [
        item["id"] for item in second["experiences"]
    ]
