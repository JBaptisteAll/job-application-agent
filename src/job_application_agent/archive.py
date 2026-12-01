"""Read the allowed files of a LinkedIn data export, without any AI call.

The rules come from `docs/archive-files.md`:

- only the files and columns listed in `ALLOWED_FILES` are read;
- file names match without regard to case, with an optional `_<digits>` suffix;
- every file is optional.

The export `.zip` is read directly and never extracted to disk.
"""

import re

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
