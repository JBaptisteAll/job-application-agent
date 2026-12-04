"""Clean the raw values read from the LinkedIn archive, without any AI call.

Only mechanical fixes are made here, listed in the "Known data quality
issues" section of `docs/archive-files.md`. Fixes that need judgment, such as
near-duplicate skills or section titles glued to the next sentence, are left
to the profile generation step.
"""

import html
import re
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

# English month abbreviations used by LinkedIn. A fixed table is used instead
# of `strptime("%b")`, whose month names depend on the computer's language.
MONTHS = {
    "jan": 1,
    "feb": 2,
    "mar": 3,
    "apr": 4,
    "may": 5,
    "jun": 6,
    "jul": 7,
    "aug": 8,
    "sep": 9,
    "oct": 10,
    "nov": 11,
    "dec": 12,
}

_SPACES = re.compile(r"[ \t ]+")
_MONTH_YEAR = re.compile(r"([A-Za-z]{3,})\.? (\d{4})")
_DAY_MONTH_YEAR = re.compile(r"(\d{1,2}) ([A-Za-z]{3,})\.? (\d{4})")
_ISO_DATE = re.compile(r"(\d{4}-\d{2}-\d{2})([ T].*)?")
_WEBSITE = re.compile(r"\[([^:\]]+):([^\]]+)\]")


def clean_text(value: str) -> str:
    """Decode HTML entities and remove extra spaces, keeping line breaks.

    `"Data &amp; BI  "` becomes `"Data & BI"`.
    """
    text = html.unescape(value)
    lines = [_SPACES.sub(" ", line).strip() for line in text.splitlines()]
    return "\n".join(lines).strip()


def _month(name: str) -> int | None:
    return MONTHS.get(name[:3].lower())


def parse_date(value: str) -> str | None:
    """Convert a LinkedIn date to ISO format.

    - `"Sep 2026"` gives `"2026-09"`
    - `"15 Nov 2026"` gives `"2026-11-15"`
    - `"2026"` gives `"2026"`
    - `"2026-11-10 08:00:00"` gives `"2026-11-10"`
    - an empty value gives None: for an end date, it means "present"

    An unknown format is returned unchanged, so no information is lost and the
    user can see it in `profil.md`.
    """
    text = clean_text(value)
    if not text:
        return None

    if match := _ISO_DATE.fullmatch(text):
        return match.group(1)
    if match := _DAY_MONTH_YEAR.fullmatch(text):
        day, name, year = match.groups()
        if month := _month(name):
            return f"{year}-{month:02d}-{int(day):02d}"
    if match := _MONTH_YEAR.fullmatch(text):
        name, year = match.groups()
        if month := _month(name):
            return f"{year}-{month:02d}"
    # A year alone, such as "2026", is already ISO and stays unchanged.
    return text


def remove_tracking(url: str) -> str:
    """Remove the `utm_*` tracking parameters of a link.

    `"https://example.com/?utm_source=linkedin&lang=fr"` gives
    `"https://example.com/?lang=fr"`. Other parameters are kept, in order.
    """
    parts = urlsplit(url)
    query = [
        (key, value)
        for key, value in parse_qsl(parts.query, keep_blank_values=True)
        if not key.lower().startswith("utm_")
    ]
    return urlunsplit(parts._replace(query=urlencode(query)))


def parse_websites(value: str) -> list[dict[str, str]]:
    """Split the `Websites` column of `Profile.csv`.

    `"[PORTFOLIO:https://example.com]"` gives
    `[{"label": "PORTFOLIO", "url": "https://example.com"}]`. Tracking
    parameters are removed from each link (see `remove_tracking`).
    """
    return [
        {"label": label.strip(), "url": remove_tracking(url.strip())}
        for label, url in _WEBSITE.findall(value)
    ]


def clean_post(value: str) -> str:
    """Repair the line breaks of a post from `Shares.csv`, then clean it.

    In the export, a line break inside a post appears as a quote, a line
    break and a quote.
    """
    text = value.replace('"\r\n"', "\n").replace('"\n"', "\n")
    return clean_text(text)
