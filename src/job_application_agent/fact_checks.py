"""Point the user to the numbers the AI may have invented (issue #25).

`check-texts` (issue #26) checks the **form** of `user_data/work/ai_texts.json`. This
module lists, without any AI call, the numbers that the user should check
while reviewing: a number of an AI text that its source text does not hold,
or a number that differs between an English text and its French version.

These are **alerts for the review**, not errors: the AI never fixes them,
and nothing is blocked. The user reads the three files before using them and
stays responsible for what they send. An invented number is the most common
and the most harmful fact an AI adds to a CV, and a number can be checked
the same way in every language.

Names (tools, companies, places) are not checked: a test on a real archive
showed that names change between languages (`Japon` and `Japan`, `SI` and
`IT`, `J+1` and `D+1`), so a check by code gave mostly false alerts, and the
AI damaged true texts while fixing them.

## Reading the numbers

The same number can be written in many ways. Before comparing, each number is
normalized, so these give the same value:

- `825 000`, `825,000`, `825.000` and `825000` give `825000`;
- `30 %` and `30%` give `30` (the sign is not part of the number);
- `1,5` and `1.5` give `1.5`, and `1,50` gives `1.5` too.

A group of exactly three digits after a comma or a dot is read as thousands
(`1,500` is `1500`), any other group as decimals (`1,5` is `1.5`).

A letter glued **after** a number is a unit or a suffix and is not read:
`138K`, `4h` and `10x` give `138`, `4` and `10`. A letter glued **before** a
number makes it part of a name: `S3`, `GPT4` or `Python3` give no number.

Known limits, documented on purpose: numbers written in words (`trois`,
`three`) are not read, and a suffix is not a multiplier: `825k` gives `825`,
which is listed for review if the source says `825 000`.
"""

import re
from typing import Any

from job_application_agent.language import tr
from job_application_agent.markers import FORMS

# A number with thousands separators (space, non-breaking spaces, comma, dot)
# followed by optional decimals, or a plain number with optional decimals.
# It never starts inside a word or another number; a letter may follow it.
_NUMBER = re.compile(
    r"(?<![\w.,])"
    r"(?:\d{1,3}(?:[ \u00a0\u202f,.]\d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)?)"
    r"(?!\d|[.,]\d)"
)
# The placeholders written by the AI or the code are not numbers.
PLACEHOLDERS = [form for forms in FORMS.values() for form in forms]
_THOUSANDS = re.compile(r"[ \u00a0\u202f,.](?=\d{3}(?:\D|$))")


def without_placeholders(text: str) -> str:
    """`"Gain de [XX ?] heures"` gives `"Gain de   heures"`."""
    for placeholder in PLACEHOLDERS:
        text = text.replace(placeholder, " ")
    return text


def normalize_number(raw: str) -> str:
    """`"825 000"` gives `"825000"`, `"1,50"` gives `"1.5"`, `"007"` gives `"7"`."""
    # Thousands separators: a separator followed by exactly three digits.
    digits = _THOUSANDS.sub("", raw)
    integer, _, decimals = digits.replace(",", ".").partition(".")
    integer = integer.lstrip("0") or "0"
    decimals = decimals.rstrip("0")
    return f"{integer}.{decimals}" if decimals else integer


def extract_numbers(text: str | None) -> set[str]:
    """Every number of `text`, normalized.

    `"Plus de 825 000 lignes, +30 % en 2023"` gives `{"825000", "30", "2023"}`.
    """
    if not text:
        return set()
    text = without_placeholders(text)
    return {normalize_number(match) for match in _NUMBER.findall(text)}


def invented_numbers(text: str | None, source: str | None) -> list[str]:
    """The numbers of `text` that `source` does not hold, sorted.

    `invented_numbers("plus de 825 000 lignes", "825 000+ lignes")` gives `[]`:
    the number is reworded, not invented.
    """
    return sorted(extract_numbers(text) - extract_numbers(source), key=_sort_key)


def numbers_differ(french: str | None, english: str | None) -> tuple[list, list]:
    """The numbers only in the French text, and those only in the English one.

    A translation keeps every number: `("12 tableaux", "12 dashboards")` gives
    `([], [])`.
    """
    fr, en = extract_numbers(french), extract_numbers(english)
    return sorted(fr - en, key=_sort_key), sorted(en - fr, key=_sort_key)


def _sort_key(number: str) -> float:
    return float(number)


# --- Checking every text of ai_texts.json --------------------------------------------

# An alert: (entry identifier, field, message), turned into a `Problem` by
# `check-texts`. Plain tuples keep this module free of any import cycle.
FactAlert = tuple[str, str, str]

FILE_LABEL = "ai_texts.json"


def _value(field: Any) -> str:
    """The text of a `{value, source}` field of `profile_data.json`, or `""`."""
    if isinstance(field, dict) and isinstance(field.get("value"), str):
        return field["value"]
    return ""


def _all_values(data: Any) -> list[str]:
    """Every text value of the archive, read from `profile_data.json`."""
    if isinstance(data, dict):
        if "value" in data and "source" in data:
            return [data["value"]] if isinstance(data["value"], str) else []
        return [text for item in data.values() for text in _all_values(item)]
    if isinstance(data, list):
        return [text for item in data for text in _all_values(item)]
    return []


def _check_source(where: str, field: str, text: Any, source: str) -> list[FactAlert]:
    """A French text holds no number missing from its source."""
    if not isinstance(text, str):
        return []
    numbers = invented_numbers(text, source)
    if not numbers:
        return []
    listed = ", ".join(numbers)
    message = tr(
        f"chiffres absents de l'archive : {listed}",
        f"figures not in the archive: {listed}",
    )
    return [(where, field, message)]


def _check_translation(
    where: str, field: str, french: Any, english: Any
) -> list[FactAlert]:
    """An English text holds the same numbers as its French version."""
    if not isinstance(french, str) or not isinstance(english, str):
        return []
    only_fr, only_en = numbers_differ(french, english)
    alerts = []
    if only_en:
        listed = ", ".join(only_en)
        message = tr(
            f"chiffres absents de la version FR : {listed}",
            f"figures not in the FR version: {listed}",
        )
        alerts.append((where, field, message))
    if only_fr:
        listed = ", ".join(only_fr)
        message = tr(
            f"chiffres de la version FR absents : {listed}",
            f"figures of the FR version missing: {listed}",
        )
        alerts.append((where, field, message))
    return alerts


def check_facts(profile: dict[str, Any], ai: dict[str, Any]) -> list[FactAlert]:
    """Every number of `ai_texts.json` to check during the review.

    - title and strengths: the French text against the whole archive;
    - degrees: against their archive name;
    - bullet points of an experience: against its description, company,
      title, location and dates;
    - project summary: against its title and description;
    - every English text: against its French version.
    """
    archive = "\n".join(_all_values(profile))
    alerts: list[FactAlert] = []

    for base in ("title", "strengths"):
        french, english = ai.get(f"{base}_fr"), ai.get(f"{base}_en")
        alerts += _check_source(FILE_LABEL, f"{base}_fr", french, archive)
        alerts += _check_translation(FILE_LABEL, f"{base}_en", french, english)

    # A degree often holds a level or a number: "RNCP niveau 6".
    for texts in ai.get("education") or []:
        if isinstance(texts, dict):
            where, source = str(texts.get("school")), str(texts.get("degree") or "")
            for key in ("degree_fr", "degree_en"):
                alerts += _check_source(where, key, texts.get(key), source)

    experiences = ai.get("experiences") or {}
    for item in profile.get("experiences") or []:
        texts = experiences.get(item.get("id"))
        if not isinstance(texts, dict):
            continue
        keys = ("description", "company", "title", "location", "start", "end")
        source = "\n".join(_value(item.get(key)) for key in keys)
        for number, bullet in enumerate(texts.get("bullets") or [], start=1):
            if not isinstance(bullet, dict):
                continue
            french, english = bullet.get("fr"), bullet.get("en")
            where = item["id"]
            alerts += _check_source(where, f"b{number} FR", french, source)
            alerts += _check_translation(where, f"b{number} EN", french, english)

    projects = ai.get("projects") or {}
    for item in profile.get("projects") or []:
        texts = projects.get(item.get("id"))
        if not isinstance(texts, dict):
            continue
        source = "\n".join((_value(item.get("title")), _value(item.get("description"))))
        french, english = texts.get("summary_fr"), texts.get("summary_en")
        where = item["id"]
        alerts += _check_source(where, "summary_fr", french, source)
        alerts += _check_translation(where, "summary_en", french, english)

    return alerts
