"""Read the allowed files of a LinkedIn data export, without any AI call.

The rules come from `docs/archive-files.md`:

- only the files and columns listed in `ALLOWED_FILES` are read;
- file names match without regard to case, with an optional `_<digits>` suffix;
- every file is optional.

The export `.zip` is read directly and never extracted to disk.
"""

import csv
import io
import re
import zipfile
from pathlib import Path

# Logical file name -> columns read. Mirrors the tables of docs/archive-files.md.
ALLOWED_FILES: dict[str, list[str]] = {
    "Profile": [
        "First Name",
        "Last Name",
        "Headline",
        "Summary",
        "Geo Location",
        "Websites",
    ],
    "Email Addresses": ["Email Address", "Primary"],
    "PhoneNumbers": ["Number", "Type"],
    "Positions": [
        "Company Name",
        "Title",
        "Description",
        "Location",
        "Started On",
        "Finished On",
    ],
    "Education": [
        "School Name",
        "Start Date",
        "End Date",
        "Notes",
        "Degree Name",
        "Activities",
    ],
    "Skills": ["Name"],
    "Certifications": ["Name", "Url", "Authority", "Started On", "Finished On"],
    "Projects": ["Title", "Description", "Url", "Started On", "Finished On"],
    "Languages": ["Name", "Proficiency"],
    "Volunteering": [
        "Company Name",
        "Role",
        "Cause",
        "Started On",
        "Finished On",
        "Description",
    ],
    "Recommendations_Received": ["Status"],
    # Only to find the address of the user (#124): no name and no message.
    "Invitations": ["Direction", "inviterProfileUrl", "inviteeProfileUrl"],
    # Optional features only.
    "Connections": [
        "First Name",
        "Last Name",
        "URL",
        "Email Address",
        "Company",
        "Position",
        "Connected On",
    ],
    "Shares": ["Date", "ShareCommentary"],
}


def find_member(names: list[str], logical_name: str) -> str | None:
    """Return the archive member that holds `logical_name`, or None if absent.

    Only files at the root of the archive are considered. The match ignores
    letter case and accepts an optional `_<digits>` suffix, so `Positions`
    matches `Positions.csv`, `positions.csv` and `Positions_123456.csv`.
    """
    pattern = re.compile(rf"{re.escape(logical_name)}(_\d+)?\.csv", re.IGNORECASE)
    for name in names:
        if "/" not in name and pattern.fullmatch(name):
            return name
    return None


# Columns that LinkedIn names differently from one file or export to another.
# Each group lists names that hold the same data; any of them is accepted.
COLUMN_ALIASES: list[set[str]] = [
    {"Started On", "Start Date"},
    {"Finished On", "End Date"},
]


def _accepted_names(column: str) -> set[str]:
    """Return the column name and all its aliases."""
    for group in COLUMN_ALIASES:
        if column in group:
            return group
    return {column}


def read_member(text: str, columns: list[str]) -> list[dict[str, str]]:
    """Parse the CSV `text` and keep only `columns`.

    - Lines before the header row, such as the notes block at the top of
      `Connections.csv`, are skipped: the header is the first row that holds
      at least one expected column.
    - A missing column gives an empty string, so a renamed or removed column
      never raises an error.
    - Rows where every kept value is empty are dropped.
    """
    rows = csv.reader(io.StringIO(text))
    expected = set().union(*(_accepted_names(column) for column in columns))

    header: list[str] | None = None
    for row in rows:
        cells = [cell.strip() for cell in row]
        if expected & set(cells):
            header = cells
            break
    if header is None:
        return []

    # Position of each kept column in the header, or None if it is missing.
    positions: dict[str, int | None] = {}
    for column in columns:
        names = _accepted_names(column)
        positions[column] = next(
            (index for index, cell in enumerate(header) if cell in names), None
        )

    records = []
    for row in rows:
        record = {
            column: row[index] if index is not None and index < len(row) else ""
            for column, index in positions.items()
        }
        if any(value.strip() for value in record.values()):
            records.append(record)
    return records


def read_archive(zip_path: Path) -> dict[str, list[dict[str, str]]]:
    """Read every allowed file of the export `.zip`, without extracting it.

    The result always has one key per entry of `ALLOWED_FILES`. A missing file
    gives an empty list. Files that are not allowed are never opened.
    """
    result: dict[str, list[dict[str, str]]] = {}
    with zipfile.ZipFile(zip_path) as archive:
        names = archive.namelist()
        for logical_name, columns in ALLOWED_FILES.items():
            member = find_member(names, logical_name)
            if member is None:
                result[logical_name] = []
                continue
            text = archive.read(member).decode("utf-8-sig")
            result[logical_name] = read_member(text, columns)
    return result
