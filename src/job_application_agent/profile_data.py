"""Turn the files read from the archive into one profile structure, without AI.

The structure follows the sections of `profil.md` (see
`docs/profil-structure.md`) and uses fixed English keys. Every value records
where it comes from:

    {"value": "Data Analyst", "source": {"file": "Positions.csv", "column": "Title"}}

A missing value is `None`, which the init command writes as `[À COMPLÉTER]`.
Experiences and projects also get an `id` (a plain string, with no source),
created by code so that the AI can attach its texts to the right entry.
The output only holds dictionaries, lists, strings, booleans and None, so it
can be serialized to JSON.

The module is named `profile_data` because `profile` is a standard library
module.
"""

import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

from job_application_agent.cleaning import clean_text, parse_date, parse_websites
from job_application_agent.identifiers import experience_id, make_unique, project_id
from job_application_agent.profile_links import own_linkedin

SCHEMA_VERSION = 1

Record = dict[str, str]
Value = dict[str, Any]

_ARCHIVE_DATE = re.compile(r"(\d{2})-(\d{2})-(\d{4})")
_WEBSITES_SOURCE = {"file": "Profile.csv", "column": "Websites"}
# The column of the user changes with the direction of the invitation.
_INVITATIONS_SOURCE = {
    "file": "Invitations.csv",
    "column": "inviterProfileUrl, inviteeProfileUrl",
}


def value(
    record: Record,
    file: str,
    column: str,
    transform: Callable[[str], Any] = clean_text,
) -> Value:
    """Return one cleaned value of `record` with its source.

    An empty value, after cleaning, becomes None.
    """
    cleaned = transform(record.get(column, ""))
    return {
        "value": cleaned if cleaned not in ("", None) else None,
        "source": {"file": file, "column": column},
    }


def archive_date_from_name(zip_path: Path) -> str | None:
    """Read the export date in the name of the `.zip`.

    `Complete_LinkedInDataExport_11-16-2026.zip` gives `2026-11-16`.
    """
    match = _ARCHIVE_DATE.search(Path(zip_path).name)
    if match is None:
        return None
    month, day, year = match.groups()
    return f"{year}-{month}-{day}"


def _identity(archive: dict[str, list[Record]]) -> dict[str, Any]:
    profile = archive["Profile"][0] if archive["Profile"] else {}
    primary = [
        row
        for row in archive["Email Addresses"]
        if row.get("Primary", "").strip().lower() == "yes"
    ]
    email = primary[0] if primary else {}
    return {
        "first_name": value(profile, "Profile.csv", "First Name"),
        "last_name": value(profile, "Profile.csv", "Last Name"),
        "headline": value(profile, "Profile.csv", "Headline"),
        "location": value(profile, "Profile.csv", "Geo Location"),
        "email": value(email, "Email Addresses.csv", "Email Address"),
        "phones": [
            value(row, "PhoneNumbers.csv", "Number") for row in archive["PhoneNumbers"]
        ],
        "websites": [
            {
                "label": {"value": site["label"], "source": dict(_WEBSITES_SOURCE)},
                "url": {"value": site["url"], "source": dict(_WEBSITES_SOURCE)},
            }
            for site in parse_websites(profile.get("Websites", ""))
        ],
        # The addresses of the other people stop here (#124).
        "linkedin_url": {
            "value": own_linkedin(archive["Invitations"]),
            "source": dict(_INVITATIONS_SOURCE),
        },
    }


def _experiences(rows: list[Record]) -> list[dict[str, Value]]:
    file = "Positions.csv"
    experiences = [
        {
            "company": value(row, file, "Company Name"),
            "title": value(row, file, "Title"),
            "location": value(row, file, "Location"),
            "start": value(row, file, "Started On", parse_date),
            "end": value(row, file, "Finished On", parse_date),
            "description": value(row, file, "Description"),
        }
        for row in rows
    ]
    # Most recent first, as in experiences.md. Positions without a start date
    # go last. ISO dates sort correctly as text.
    experiences = sorted(
        experiences,
        key=lambda item: item["start"]["value"] or "",
        reverse=True,
    )
    ids = make_unique(
        [
            experience_id(item["company"]["value"], item["start"]["value"])
            for item in experiences
        ]
    )
    return [{"id": id_, **item} for id_, item in zip(ids, experiences, strict=True)]


def _education(rows: list[Record]) -> list[dict[str, Value]]:
    file = "Education.csv"
    return [
        {
            "school": value(row, file, "School Name"),
            "degree": value(row, file, "Degree Name"),
            "start": value(row, file, "Start Date", parse_date),
            "end": value(row, file, "End Date", parse_date),
            "notes": value(row, file, "Notes"),
            "activities": value(row, file, "Activities"),
        }
        for row in rows
    ]


def _certifications(rows: list[Record]) -> list[dict[str, Value]]:
    file = "Certifications.csv"
    return [
        {
            "name": value(row, file, "Name"),
            "authority": value(row, file, "Authority"),
            "url": value(row, file, "Url"),
            "start": value(row, file, "Started On", parse_date),
            "end": value(row, file, "Finished On", parse_date),
        }
        for row in rows
    ]


def _projects(rows: list[Record]) -> list[dict[str, Value]]:
    file = "Projects.csv"
    projects = [
        {
            "title": value(row, file, "Title"),
            "description": value(row, file, "Description"),
            "url": value(row, file, "Url"),
            "start": value(row, file, "Started On", parse_date),
            "end": value(row, file, "Finished On", parse_date),
        }
        for row in rows
    ]
    ids = make_unique([project_id(item["title"]["value"]) for item in projects])
    return [{"id": id_, **item} for id_, item in zip(ids, projects, strict=True)]


def _languages(rows: list[Record]) -> list[dict[str, Value]]:
    file = "Languages.csv"
    return [
        {
            "name": value(row, file, "Name"),
            "proficiency": value(row, file, "Proficiency"),
        }
        for row in rows
    ]


def _volunteering(rows: list[Record]) -> list[dict[str, Value]]:
    file = "Volunteering.csv"
    return [
        {
            "organization": value(row, file, "Company Name"),
            "role": value(row, file, "Role"),
            "cause": value(row, file, "Cause"),
            "start": value(row, file, "Started On", parse_date),
            "end": value(row, file, "Finished On", parse_date),
            "description": value(row, file, "Description"),
        }
        for row in rows
    ]


def _references(rows: list[Record]) -> Value:
    visible = any(row.get("Status", "").strip().upper() == "VISIBLE" for row in rows)
    return {
        "value": visible,
        "source": {"file": "Recommendations_Received.csv", "column": "Status"},
    }


def build_profile_data(
    archive: dict[str, list[Record]], archive_date: str | None = None
) -> dict[str, Any]:
    """Build the profile structure from the result of `read_archive`.

    `Connections` and `Shares` are left out: they feed optional features
    (contacts, writing style), not the profile itself.
    """
    return {
        "schema_version": SCHEMA_VERSION,
        "archive_date": archive_date,
        "identity": _identity(archive),
        "summary": value(
            archive["Profile"][0] if archive["Profile"] else {},
            "Profile.csv",
            "Summary",
        ),
        "experiences": _experiences(archive["Positions"]),
        "education": _education(archive["Education"]),
        "skills": [value(row, "Skills.csv", "Name") for row in archive["Skills"]],
        "certifications": _certifications(archive["Certifications"]),
        "projects": _projects(archive["Projects"]),
        "languages": _languages(archive["Languages"]),
        "volunteering": _volunteering(archive["Volunteering"]),
        "references_on_request": _references(archive["Recommendations_Received"]),
    }
