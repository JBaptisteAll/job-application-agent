"""Create the stable identifiers of experiences and projects, without AI.

The rules come from `docs/experience-project-files.md`:

- an experience is identified by its company and start date:
  `exemple-sa-2024-03`;
- a project is identified by its main title, before any subtitle, cut to
  40 characters at most: `suivi-ventes`;
- an identifier is lowercase and only uses `a-z`, `0-9` and hyphens, with
  accents, emojis and punctuation removed;
- if two entries would get the same identifier, the second one ends with
  `-2`, the third one with `-3`, and so on.

Identifiers are created by `init-profil`, before the AI writes any text, so
that the AI can attach each text to the right entry.
"""

import re
import unicodedata

_NOT_ALLOWED = re.compile(r"[^a-z0-9]+")

# A subtitle starts after ":" or "|", or after a dash with spaces around it.
# A dash inside a word, as in "E-commerce", is not a separator.
_SUBTITLE = re.compile(r"\s*[:|]|\s+[-–—]\s+")

PROJECT_ID_MAX_LENGTH = 40


def slugify(text: str | None) -> str:
    """Turn a text into an identifier part.

    `"Café & Co. 🚀"` gives `"cafe-co"`. An empty result gives `""`.
    """
    if not text:
        return ""
    # NFKD splits "é" into "e" plus an accent, which is then dropped.
    decomposed = unicodedata.normalize("NFKD", text)
    ascii_text = decomposed.encode("ascii", "ignore").decode("ascii")
    return _NOT_ALLOWED.sub("-", ascii_text.lower()).strip("-")


def file_part(text: str | None, max_length: int = 50) -> str:
    """A part of a file name that a recruiter reads: `"Data Analyst - Prix"`
    gives `"Data_Analyst_Prix"`.

    Accents and signs are removed, so that the name survives an email or an
    application form. A long text is cut between two words.
    """
    plain = unicodedata.normalize("NFKD", text or "")
    plain = plain.encode("ascii", "ignore").decode()
    result = ""
    for word in re.findall(r"[A-Za-z0-9]+", plain):
        longer = f"{result}_{word}" if result else word
        if len(longer) > max_length:
            break
        result = longer
    return result


def experience_id(company: str | None, start: str | None) -> str:
    """`"Exemple SA"` and `"2024-03"` give `"exemple-sa-2024-03"`.

    A missing company gives `experience`, a missing start date is left out.
    """
    parts = [slugify(company) or "experience", slugify(start)]
    return "-".join(part for part in parts if part)


def main_title(name: str | None) -> str:
    """The title before its subtitle.

    `"Behind the Stream: Analyzing Netflix"` gives `"Behind the Stream"`. A
    title that starts with a separator, or has no main title, is kept whole.
    """
    if not name:
        return ""
    title = _SUBTITLE.split(name, maxsplit=1)[0]
    return title if slugify(title) else name


def shorten(identifier: str, max_length: int = PROJECT_ID_MAX_LENGTH) -> str:
    """Cut an identifier to `max_length` characters, between two words.

    A single word longer than `max_length` is cut in the middle, as the only
    way to respect the limit.
    """
    if len(identifier) <= max_length:
        return identifier
    cut = identifier[: max_length + 1]
    if "-" in cut:
        return cut.rsplit("-", 1)[0]
    return identifier[:max_length]


def project_id(name: str | None) -> str:
    """`"📊 Suivi des ventes : tableau de bord"` gives `"suivi-des-ventes"`.

    Only the main title is kept, cut to 40 characters at most. A name with
    no letter or digit, such as an emoji alone, gives `projet`.
    """
    return shorten(slugify(main_title(name))) or "projet"


def make_unique(ids: list[str]) -> list[str]:
    """Add `-2`, `-3`… to repeated identifiers, keeping the first one as it is.

    `["a", "b", "a", "a"]` gives `["a", "b", "a-2", "a-3"]`.
    """
    taken: set[str] = set()
    unique = []
    for base in ids:
        candidate, number = base, 1
        while candidate in taken:
            number += 1
            candidate = f"{base}-{number}"
        taken.add(candidate)
        unique.append(candidate)
    return unique
