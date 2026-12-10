"""Compare two versions of the profile data, without AI (issue #24).

`update-profil` reads a newer LinkedIn archive and compares it with the copy
saved by `write-profile` (`user_data/archive_snapshot.json`). Both sides have
the shape built by `profile_data`. The comparison only reads the two archives:
it never reads `profil.md`, `experiences.md` or `projets.md`, so the user's
corrections play no part in it, and nothing here writes a file.

Each difference is a `Change` of one of three kinds:

- `new`: an entry of the new archive that the previous one did not have;
- `missing`: an entry of the previous archive that the new one no longer has;
- `changed`: the same entry, or the same identity field, with another value.

Entries are matched with a key: the existing identifier for experiences and
projects, and a few fields for the other sections (see `ENTRY_SECTIONS`).
Keys and values are compared without case for keys, and without extra spaces
or line breaks for both, so an invisible difference is never reported.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

NEW = "new"
MISSING = "missing"
CHANGED = "changed"


@dataclass(frozen=True)
class Change:
    """One difference between the previous archive and the new one.

    `label` names the entry for the user (an identifier, a skill name, or
    a few fields joined by " — "). `field` is set for `changed` only.
    `entry` is the whole entry: the new one for `new` and `changed`, the
    previous one for `missing`. Later steps use it to add a new entry.
    """

    section: str
    kind: str
    label: str
    field: str | None = None
    before: Any = None
    after: Any = None
    entry: Any = None


# Identity fields holding one value, then those holding a list.
IDENTITY_FIELDS = ["first_name", "last_name", "headline", "location", "email"]
IDENTITY_LISTS = ["phones", "websites"]


@dataclass(frozen=True)
class EntrySection:
    """How to match and compare the entries of one section."""

    key_fields: list[str]
    compared: list[str]
    uses_id: bool = False


ENTRY_SECTIONS: dict[str, EntrySection] = {
    "experiences": EntrySection(
        key_fields=["id"],
        compared=["company", "title", "location", "start", "end", "description"],
        uses_id=True,
    ),
    "projects": EntrySection(
        key_fields=["id"],
        compared=["title", "description", "url", "start", "end"],
        uses_id=True,
    ),
    "certifications": EntrySection(
        key_fields=["name", "authority"], compared=["url", "start", "end"]
    ),
    "education": EntrySection(
        key_fields=["school", "degree"],
        compared=["start", "end", "notes", "activities"],
    ),
    "languages": EntrySection(key_fields=["name"], compared=["proficiency"]),
    "volunteering": EntrySection(
        key_fields=["organization", "start"],
        compared=["role", "cause", "end", "description"],
    ),
}

# Order of the sections in the result, as in profil.md.
SECTION_ORDER = [
    "identity",
    "summary",
    "experiences",
    "education",
    "skills",
    "certifications",
    "projects",
    "languages",
    "volunteering",
    "references_on_request",
]


def plain(item: Any) -> Any:
    """The bare value of a `{value, source}` item, or the item itself."""
    if isinstance(item, dict) and "source" in item and "value" in item:
        return item["value"]
    return item


def normalize(value: Any) -> Any:
    """A value ready to compare: spaces collapsed, empty text as None."""
    value = plain(value)
    if isinstance(value, str):
        value = " ".join(value.split())
        return value or None
    if isinstance(value, list):
        return [normalize(item) for item in value]
    if isinstance(value, dict):
        return {name: normalize(item) for name, item in value.items()}
    return value


def match_key(value: Any) -> str:
    """A key that ignores case and extra spaces."""
    text = normalize(value)
    return "" if text is None else str(text).casefold()


def entry_value(entry: dict[str, Any], field: str) -> Any:
    """A field of an entry: the identifier as it is, any other field unwrapped."""
    return entry.get(field) if field == "id" else plain(entry.get(field))


def keyed(
    entries: list[Any], key_of: Callable[[Any], str], label_of: Callable[[Any], str]
) -> dict[str, tuple[str, Any]]:
    """Index entries by key. A repeated key gets `#2`, `#3`, so none is lost."""
    indexed: dict[str, tuple[str, Any]] = {}
    for entry in entries:
        key, label = key_of(entry), label_of(entry)
        number = 2
        unique = key
        while unique in indexed:
            unique, number = f"{key}#{number}", number + 1
        indexed[unique] = (label, entry)
    return indexed


def compare_entries(
    section: str,
    before: dict[str, tuple[str, Any]],
    after: dict[str, tuple[str, Any]],
    compared: list[str],
) -> list[Change]:
    """New entries, then changed ones, then missing ones, each in archive order."""
    new = [
        Change(section, NEW, label, entry=entry)
        for key, (label, entry) in after.items()
        if key not in before
    ]
    changed = []
    for key, (label, entry) in after.items():
        if key not in before:
            continue
        previous = before[key][1]
        for field in compared:
            old, current = plain(previous.get(field)), plain(entry.get(field))
            if normalize(old) != normalize(current):
                changed.append(
                    Change(section, CHANGED, label, field, old, current, entry)
                )
    missing = [
        Change(section, MISSING, label, entry=entry)
        for key, (label, entry) in before.items()
        if key not in after
    ]
    return new + changed + missing


def compare_section(section: str, old: list[Any], new: list[Any]) -> list[Change]:
    """Compare the entries of one section of `ENTRY_SECTIONS`."""
    rules = ENTRY_SECTIONS[section]

    def key_of(entry: dict[str, Any]) -> str:
        return "|".join(match_key(entry_value(entry, f)) for f in rules.key_fields)

    def label_of(entry: dict[str, Any]) -> str:
        parts = [entry_value(entry, f) for f in rules.key_fields]
        return " — ".join(str(part) for part in parts if part)

    return compare_entries(
        section,
        keyed(old, key_of, label_of),
        keyed(new, key_of, label_of),
        rules.compared,
    )


def compare_skills(old: list[Any], new: list[Any]) -> list[Change]:
    """Skills are only new or missing: a skill has nothing else to change."""

    def label_of(item: Any) -> str:
        return str(plain(item))

    old_named = [item for item in old if normalize(item)]
    new_named = [item for item in new if normalize(item)]
    return compare_entries(
        "skills",
        keyed(old_named, match_key, label_of),
        keyed(new_named, match_key, label_of),
        [],
    )


def compare_identity(old: dict[str, Any], new: dict[str, Any]) -> list[Change]:
    """Each identity field, compared as a whole (a list of phones is one field)."""
    changes = []
    for field in IDENTITY_FIELDS + IDENTITY_LISTS:
        before, after = normalize(old.get(field)), normalize(new.get(field))
        if field in IDENTITY_LISTS:
            before, after = before or [], after or []
        if before != after:
            changes.append(
                Change("identity", CHANGED, field, field, before, after, after)
            )
    return changes


def compare_single(section: str, old: Any, new: Any) -> list[Change]:
    """A section holding a single value, such as the LinkedIn summary."""
    before, after = plain(old), plain(new)
    if normalize(before) == normalize(after):
        return []
    return [Change(section, CHANGED, section, section, before, after, after)]


def compare_profiles(old: dict[str, Any], new: dict[str, Any]) -> list[Change]:
    """Every difference between the previous profile data and the new one.

    Sections come in the order of `profil.md`. An empty list means the new
    archive brings nothing new.
    """
    changes: list[Change] = []
    for section in SECTION_ORDER:
        before, after = old.get(section), new.get(section)
        if section == "identity":
            changes += compare_identity(before or {}, after or {})
        elif section == "skills":
            changes += compare_skills(before or [], after or [])
        elif section in ENTRY_SECTIONS:
            changes += compare_section(section, before or [], after or [])
        else:
            changes += compare_single(section, before, after)
    return changes
