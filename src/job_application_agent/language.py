"""The interface language: French or English (issue #55).

The interface language is the one of everything the user reads: questions,
messages, labels of the profile files. It never changes the language of a CV or
a cover letter, which follows the offer.

Every text is written in both languages, side by side, so that one can never be
forgotten:

- `tr("Fichier introuvable", "File not found")` gives the text to show now;
- `Text("...", "...")` keeps a constant, and gives the right text when shown.

Each command calls `use_interface_language()` once, at its start. The language
is the one of `profil.md`. Before this file exists, it is the one given to
`init-profil` with question 0, kept in `questions.json`. French is the default.
"""

import json
import re
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from job_application_agent.paths import PROFIL_PATH, QUESTIONS_PATH

FRENCH, ENGLISH = "fr", "en"
LANGUAGES = (FRENCH, ENGLISH)

_FRONT_MATTER_LINE = re.compile(r"interface_language\s*:\s*[\"']?(\w+)")

# One command shows one language: a plain value is enough.
_state = {"language": FRENCH}


def as_language(value: object) -> str | None:
    """`"EN"` gives `"en"`. Anything else than a known language gives None."""
    language = value.strip().lower() if isinstance(value, str) else None
    return language if language in LANGUAGES else None


def current_language() -> str:
    return _state["language"]


def set_language(language: object) -> None:
    """Choose the language of the next texts. An unknown one gives French."""
    _state["language"] = as_language(language) or FRENCH


@contextmanager
def in_language(language: object) -> Iterator[None]:
    """Write some texts in another language, then come back to the current one."""
    former = current_language()
    set_language(language)
    try:
        yield
    finally:
        set_language(former)


def tr(french: str, english: str) -> str:
    """The version of a text to show in the interface language."""
    return english if current_language() == ENGLISH else french


@dataclass(frozen=True)
class Text:
    """A constant text in both languages, read when it is shown."""

    fr: str
    en: str

    def __str__(self) -> str:
        return tr(self.fr, self.en)

    def versions(self) -> tuple[str, str]:
        return self.fr, self.en


def front_matter_language(text: str) -> str | None:
    """The `interface_language` at the top of a profile file, or None."""
    lines = text.lstrip("\ufeff").lstrip().splitlines()
    if not lines or lines[0].strip() != "---":
        return None
    for line in lines[1:]:
        if line.strip() == "---":
            return None
        match = _FRONT_MATTER_LINE.match(line.strip())
        if match:
            return as_language(match[1])
    return None


def interface_language(root: Path = Path(".")) -> str:
    """The language chosen by the user. It never fails: French by default."""
    try:
        found = front_matter_language((root / PROFIL_PATH).read_text(encoding="utf-8"))
        return found or FRENCH
    except (OSError, UnicodeDecodeError):
        pass
    try:
        questions = json.loads((root / QUESTIONS_PATH).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return FRENCH
    if not isinstance(questions, dict):
        return FRENCH
    return as_language(questions.get("interface_language")) or FRENCH


def use_interface_language() -> None:
    """Called once at the start of each command."""
    set_language(interface_language())
