"""Read `profil.md`, as reviewed by the user, without AI (issue #27).

Every step of the application workflow (offer analysis #29, CV and cover
letter #28) starts from this reading, never from the LinkedIn archive. This
module is the reverse of `profile_writer`: it knows the labels of both languages
(`labels.py`) and gives back the same English keys. The module
`entries_reader` reads `experiences.md` and `projets.md` with the same rules
and the functions defined here.

Rules applied by the code:

- the `<!-- src: ... -->` comments are removed;
- `[INCOMPLETE]`, `[INVISIBLE]` and `N/A` become None, so nothing hidden or
  missing can reach a document. The former French marks do too (`markers.py`);
- a file is read in French, in English or in both, whatever the interface
  language (#55). An answer with fixed choices gives its French value;
- in a long text, `[INVISIBLE]` hides the whole text, and any other
  placeholder only removes its sentence;
- a table row or an entry whose name is `[INVISIBLE]` is left out;
- a line that is not understood is skipped and listed in the warnings.

The reading only stops, with a `ReadError`, when the file cannot be read at
all: missing file, broken front matter, no known section. The user edits the
file by hand, so spaces, blank lines, letter case and the order of the
fields do not matter.
"""

import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from job_application_agent.contact import hide_contact
from job_application_agent.labels import (
    CHOICES,
    LABEL_FORMS,
    PRESENT,
    PRESENT_TEXT,
    choice_value,
    label,
    label_key,
)
from job_application_agent.language import tr
from job_application_agent.markers import (
    HIDDEN,
    has_placeholder,
    is_empty,
    is_hidden,
    normalized,
)

# A source comment, or any other HTML comment, even on several lines. A
# comment the user left open stops at the end of its line.
COMMENT = re.compile(r"<!--(?:(?!<!--|-->)[\s\S])*-->|<!--[^\n]*")
FIELD = re.compile(r"\s*[-*+]\s+(?P<label>[^:]+?)\s*:(?P<value>.*)")
HEADING = re.compile(r"(?P<level>#{2,3})\s+(?P<title>.*\S)")
SECTION_NUMBER = re.compile(r"(\d+)\s*\.")
TABLE_SEPARATOR = re.compile(r"[\s|:-]*-[\s|:-]*")
CELL_LIMIT = re.compile(r"(?<!\\)\|")
# A new part of a long text: after a blank line, or before a list item.
PART_LIMIT = re.compile(r"\n(?=\s*\n|\s*[-*+•]\s)")
SENTENCE_LIMIT = re.compile(r"(?<=[.!?…])\s+(?=[A-ZÀ-ÖØ-Þ«\"“])")

SECTIONS = [
    "identity",
    "search",
    "positioning",
    "experiences",
    "education",
    "skills",
    "certifications",
    "projects",
    "languages",
    "volunteering",
    "references",
    "style",
    "misc",
]
# Left out by `write-profile` when the user answered `aucun`.
OPTIONAL_SECTIONS = {"style"}
# A single line pointing to `experiences.md` or `projets.md`.
POINTER_SECTIONS = {"experiences", "projects"}

IDENTITY_FIELDS = [
    "first_name",
    "last_name",
    "title_fr",
    "title_en",
    "email",
    "phone",
    "linkedin_url",
    "portfolio",
    "github_url",
]
# The links that the user may choose not to show on the CV.
LINK_FIELDS = ["linkedin_url", "portfolio", "github_url"]
SEARCH_FIELDS = [
    "target_roles",
    "contract_types",
    "remote",
    "availability",
    "long_term_ambition",
    "not_wanted",
]
LIST_FIELDS = ["target_roles", "contract_types"]
ZONE_COLUMNS = ["zone", "cv_location"]
POSITIONING_BLOCKS = ["summary", "strengths_fr", "strengths_en"]
EDUCATION_FIELDS = [
    "school",
    "degree_fr",
    "degree_en",
    "field_fr",
    "field_en",
    "start",
    "end",
    "details",
]
VOLUNTEERING_FIELDS = [
    "organization",
    "role",
    "cause",
    "start",
    "end",
    "description",
]
# The only fields that hold a text of several lines, copied from the archive.
LONG_FIELDS = {"details", "description"}

# Tables: their columns, and the columns that name the row.
TABLES = {
    "skills": (["skill_fr", "skill_en", "featured"], ["skill_fr", "skill_en"]),
    "certifications": (
        ["certification", "authority", "certification_date", "url"],
        ["certification"],
    ),
    "languages": (["language", "proficiency_fr", "proficiency_en"], ["language"]),
    "misc": (["misc_type", "text_fr", "text_en"], ["text_fr", "text_en"]),
}


# Long enough to recognize a bullet point left out.
LEFT_OUT_LENGTH = 100


class ReadError(Exception):
    """A file that cannot be read at all, shown to the user as a message."""


@dataclass(frozen=True)
class Line:
    """A line of a profile file, with its number, comments removed."""

    number: int
    text: str


@dataclass(frozen=True)
class ReadWarning:
    """A line skipped by the reading, so that the user can fix it."""

    file: str
    message: str
    line: int | None = None
    # Understood, but left out of every CV because of `[XX ?]` (#127).
    missing_figure: bool = False

    def __str__(self) -> str:
        if self.line is None:
            place = self.file
        else:
            place = tr(
                f"{self.file}, ligne {self.line}", f"{self.file}, line {self.line}"
            )
        return tr(f"{place} : {self.message}", f"{place}: {self.message}")


@dataclass
class Warnings:
    """The warnings of one file, in the order of the reading."""

    file: str
    items: list[ReadWarning] = field(default_factory=list)

    def add(self, message: str, line: Line | None = None) -> None:
        number = None if line is None else line.number
        self.items.append(ReadWarning(self.file, message, number))

    def missing_figure(self, text: str, line: Line) -> None:
        message = quoted(text, LEFT_OUT_LENGTH)
        self.items.append(ReadWarning(self.file, message, line.number, True))

    def skipped(self, line: Line) -> None:
        text = quoted(hide_contact(line.text))
        self.add(
            tr(
                f"ligne non comprise, ignorée : {text}",
                f"line not understood, skipped: {text}",
            ),
            line,
        )


def shorten(text: str, limit: int = 60) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def quoted(text: str, limit: int = 60) -> str:
    """The start of a text, between the quotation marks of the language."""
    return tr(f"« {shorten(text, limit)} »", f'"{shorten(text, limit)}"')


# --- Values -------------------------------------------------------------------


def read_value(text: str) -> str | None:
    """A short value, or None when it is empty or holds a placeholder."""
    if is_empty(text) or has_placeholder(text):
        return None
    return " ".join(text.split())


def read_text(text: str) -> str | None:
    """A long text, without the sentences that hold a placeholder.

    `[INVISIBLE]` hides the whole text, even when the user wrote it on
    the first line and left the former text below.

    A sentence is cut only before a capital letter, so an abbreviation such
    as `env. [XX ?]` never leaves half a sentence behind.
    """
    text = text.strip()
    if is_empty(text) or has_placeholder(text, [HIDDEN]):
        return None
    if not has_placeholder(text):
        return text
    parts = []
    for part in PART_LIMIT.split(text):
        if has_placeholder(part):
            sentences = SENTENCE_LIMIT.split(part)
            kept = [item for item in sentences if not has_placeholder(item)]
            if not kept:
                continue
            part = " ".join(kept)
        parts.append(part)
    return "\n".join(parts).strip() or None


def read_list(text: str) -> list[str]:
    """`"CDI, CDD"` gives `["CDI", "CDD"]`. Nothing to show gives `[]`."""
    values = [read_value(item) for item in text.split(",")]
    return [value for value in values if value]


def read_yes_no(text: str, line: Line, warnings: Warnings) -> bool | None:
    """`oui` or `yes` gives True, `non` or `no` False, nothing to show None."""
    answer = normalized(text).strip(". ")
    if answer in LABEL_FORMS["yes"]:
        return True
    if answer in LABEL_FORMS["no"]:
        return False
    if read_value(text) is not None:
        warnings.add(
            tr(
                f"« oui » ou « non » attendu, lu {quoted(text)}",
                f'"yes" or "no" expected, read {quoted(text)}',
            ),
            line,
        )
    return None


# --- The file, cut into sections ----------------------------------------------


def read_lines(path: Path, name: str) -> list[Line]:
    """The lines of a file, without any comment, with their numbers."""
    try:
        # `utf-8-sig`: some Windows editors add a mark at the start.
        text = path.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        raise ReadError(
            tr(
                f"{name} : fichier introuvable. Lance /init-profil pour le créer.",
                f"{name}: file not found. Run /init-profil to create it.",
            )
        ) from None
    except UnicodeDecodeError:
        raise ReadError(
            tr(
                f"{name} : fichier illisible. Enregistre-le en UTF-8.",
                f"{name}: unreadable file. Save it in UTF-8.",
            )
        ) from None
    text = unicodedata.normalize("NFC", text)
    # The line breaks of a removed comment are kept, so numbers stay right.
    text = COMMENT.sub(lambda match: "\n" * match.group().count("\n"), text)
    return [
        Line(number, line.rstrip())
        for number, line in enumerate(text.split("\n"), start=1)
    ]


def read_front_matter(
    lines: list[Line], warnings: Warnings
) -> tuple[dict[str, Any], list[Line]]:
    """The values between the two `---` lines, and the lines that follow."""
    start = next((index for index, line in enumerate(lines) if line.text), None)
    if start is None:
        raise ReadError(
            tr(
                f"{warnings.file} : le fichier est vide.",
                f"{warnings.file}: the file is empty.",
            )
        )
    if lines[start].text.strip() != "---":
        raise ReadError(
            tr(
                f"{warnings.file}, ligne {lines[start].number} : le fichier doit "
                "commencer par l'en-tête, entre deux lignes « --- ».",
                f"{warnings.file}, line {lines[start].number}: the file must start "
                'with its header, between two "---" lines.',
            )
        )
    values: dict[str, str] = {}
    for index, line in enumerate(lines[start + 1 :], start=start + 1):
        if line.text.strip() == "---":
            return front_matter_values(values), lines[index + 1 :]
        if HEADING.fullmatch(line.text) or line.text.startswith(">"):
            break
        key, colon, value = line.text.partition(":")
        if colon:
            values[key.strip()] = value.strip().strip("\"'")
        elif line.text:
            warnings.skipped(line)
    raise ReadError(
        tr(
            f"{warnings.file}, ligne {lines[start].number} : la ligne « --- » qui "
            "ferme l'en-tête est introuvable.",
            f'{warnings.file}, line {lines[start].number}: the "---" line that '
            "closes the header is missing.",
        )
    )


def front_matter_values(values: dict[str, str]) -> dict[str, Any]:
    version = values.get("schema_version", "")
    archive_date = values.get("archive_date")
    return {
        "schema_version": int(version) if version.isdecimal() else None,
        "interface_language": values.get("interface_language") or None,
        "archive_date": None if archive_date in (None, "", "null") else archive_date,
        "generated_on": values.get("generated_on") or None,
        "reviewed": values.get("reviewed", "").lower() == "true",
    }


def section_key(title: str) -> str | None:
    """The section of a `## ` title, found by its name, then by its number.

    A section whose title was changed is still read: `## 5. Études` is the
    section `education`.
    """
    for key in SECTIONS:
        if normalized(title) in LABEL_FORMS[key]:
            return key
    number = SECTION_NUMBER.match(title)
    if number and 1 <= int(number[1]) <= len(SECTIONS):
        return SECTIONS[int(number[1]) - 1]
    return None


def split_sections(lines: list[Line], warnings: Warnings) -> dict[str, list[Line]]:
    """The lines of each section, without its `## ` title."""
    sections: dict[str, list[Line]] = {}
    # Before the first section: only the "About this file" text (`>` lines).
    current: list[Line] | None = None
    in_about = True
    for line in lines:
        heading = HEADING.fullmatch(line.text)
        if heading and heading["level"] == "##":
            in_about = False
            key = section_key(heading["title"])
            if key is None:
                warnings.add(
                    tr(
                        f"section inconnue, ignorée : {quoted(heading['title'])}",
                        f"unknown section, skipped: {quoted(heading['title'])}",
                    ),
                    line,
                )
                current = None
            elif key in sections:
                warnings.add(
                    tr(
                        f"section en double, ignorée : {quoted(heading['title'])}",
                        f"section written twice, skipped: {quoted(heading['title'])}",
                    ),
                    line,
                )
                current = None
            else:
                current = sections[key] = []
        elif current is not None:
            current.append(line)
        elif in_about and line.text and not line.text.lstrip().startswith(">"):
            warnings.skipped(line)
    return sections


# --- The content of a section -------------------------------------------------


def raw_fields(
    lines: list[Line], keys: list[str], warnings: Warnings
) -> dict[str, tuple[str, Line]]:
    """The `- Label : value` lines, as written by the user, by key.

    The text of a long field goes on until the next known label.
    """
    fields: dict[str, tuple[str, Line]] = {}
    long_key = None
    for line in lines:
        match = FIELD.fullmatch(line.text)
        key = label_key(match["label"], keys) if match else None
        if match and key and key not in fields:
            fields[key] = (match["value"].strip(), line)
            long_key = key if key in LONG_FIELDS else None
        elif long_key:
            text, first = fields[long_key]
            fields[long_key] = (f"{text}\n{line.text}", first)
        elif key:
            warnings.add(
                tr(
                    f"champ en double, ignoré : {quoted(label(key))}",
                    f"field written twice, skipped: {quoted(label(key))}",
                ),
                line,
            )
        elif line.text and not is_empty(line.text):
            warnings.skipped(line)
    return fields


def read_fields(
    lines: list[Line], keys: list[str], warnings: Warnings
) -> dict[str, Any]:
    """The value of every key of `keys`. A missing line gives None."""
    fields = raw_fields(lines, keys, warnings)
    values: dict[str, Any] = {}
    for key in keys:
        text = fields[key][0] if key in fields else ""
        if key in LIST_FIELDS:
            values[key] = [read_choice(key, item) for item in read_list(text)]
        elif key in LONG_FIELDS:
            values[key] = read_text(text)
        else:
            values[key] = read_choice(key, read_value(text))
    return values


def read_choice(key: str, value: Any) -> Any:
    """The French value of an answer with fixed choices, or the value as it is.

    The next steps know one word only: `hybrid` gives `hybride`, and the end
    date `present` gives `présent`.
    """
    if not isinstance(value, str):
        return value
    if key == "end" and normalized(value) in map(normalized, PRESENT_TEXT.versions()):
        return PRESENT
    return (choice_value(key, value) if key in CHOICES else None) or value


def split_blocks(
    lines: list[Line], keys: list[str]
) -> tuple[list[Line], dict[str, list[Line]]]:
    """The lines before the first known `### ` title, then those of each one.

    Any other title belongs to the text around it.
    """
    before: list[Line] = []
    blocks: dict[str, list[Line]] = {}
    current = before
    for line in lines:
        heading = HEADING.fullmatch(line.text)
        key = None
        if heading and heading["level"] == "###":
            key = label_key(heading["title"], keys)
        if key and key not in blocks:
            current = blocks[key] = []
        else:
            current.append(line)
    return before, blocks


def read_block(lines: list[Line]) -> str | None:
    return read_text("\n".join(line.text for line in lines))


def cells_of(text: str) -> list[str]:
    """The cells of a table row, with `\\|` read as a plain `|`."""
    text = text.strip().removeprefix("|")
    if text.endswith("|") and not text.endswith("\\|"):
        text = text[:-1]
    return [cell.strip().replace("\\|", "|") for cell in CELL_LIMIT.split(text)]


def read_table(
    lines: list[Line], columns: list[str], names: list[str], warnings: Warnings
) -> list[dict[str, Any]]:
    """The rows of a table, as dictionaries. No table gives an empty list.

    The title row gives the order of the columns, so the user can move them.
    A row is left out when one of its `names` is `[INVISIBLE]`, or when
    it holds no text at all.
    """
    rows: list[dict[str, Any]] = []
    order: list[str] | None = None
    for line in lines:
        if is_empty(line.text):
            continue
        if not line.text.lstrip().startswith("|"):
            warnings.skipped(line)
            continue
        if TABLE_SEPARATOR.fullmatch(line.text):
            continue
        cells = cells_of(line.text)
        if order is None:
            found = [label_key(cell, columns) for cell in cells]
            if set(found) == set(columns) and len(found) == len(columns):
                order = [key for key in found if key]
                continue
            # The title row was removed or renamed: use the usual order.
            order = columns
            warnings.add(
                tr(
                    "titres de colonnes non reconnus dans le tableau",
                    "column titles of the table not recognized",
                ),
                line,
            )
            following = [other for other in lines if other.number > line.number]
            if following and TABLE_SEPARATOR.fullmatch(following[0].text):
                continue
        if len(cells) != len(order):
            warnings.add(
                tr(
                    f"{len(order)} colonnes attendues, {len(cells)} lues, ligne "
                    f"ignorée : {quoted(line.text)}",
                    f"{len(order)} columns expected, {len(cells)} read, line "
                    f"skipped: {quoted(line.text)}",
                ),
                line,
            )
            continue
        raw = dict(zip(order, cells, strict=True))
        if any(is_hidden(raw[name]) for name in names):
            continue
        row = {
            key: read_yes_no(raw[key], line, warnings)
            if key == "featured"
            else read_choice(key, read_value(raw[key]))
            for key in columns
        }
        if any(isinstance(value, str) for value in row.values()):
            rows.append(row)
    return rows


def read_entries(
    lines: list[Line], keys: list[str], warnings: Warnings
) -> list[dict[str, Any]]:
    """The `### ` entries of a section. The first key names the entry.

    An entry whose name is `[INVISIBLE]` is left out. An entry without
    its name line takes the name of its title.
    """
    groups: list[tuple[str, list[Line]]] = [("", [])]
    for line in lines:
        heading = HEADING.fullmatch(line.text)
        if heading and heading["level"] == "###":
            groups.append((heading["title"], []))
        else:
            groups[-1][1].append(line)

    entries = []
    for title, content in groups:
        raw_name = title
        for line in content:
            match = FIELD.fullmatch(line.text)
            if match and label_key(match["label"], keys) == keys[0]:
                raw_name = match["value"]
                break
        entry = read_fields(content, keys, warnings)
        if is_hidden(title) or is_hidden(raw_name):
            continue
        entry[keys[0]] = read_value(raw_name)
        if any(entry.values()):
            entries.append(entry)
    return entries


# --- The whole file -----------------------------------------------------------


def read_identity(lines: list[Line], warnings: Warnings) -> dict[str, Any]:
    """The identity, and the links marked `[INVISIBLE]` (issue #123).

    A hidden link and a link left to complete are both None. Only the second
    one is worth a reminder to the user.
    """
    identity = read_fields(lines, IDENTITY_FIELDS, warnings)
    # Read a second time: the warnings of these lines are already given.
    raw = raw_fields(lines, LINK_FIELDS, Warnings(warnings.file))
    hidden = [key for key in LINK_FIELDS if key in raw and is_hidden(raw[key][0])]
    return identity | {"hidden_links": hidden}


def read_search(lines: list[Line], warnings: Warnings) -> dict[str, Any]:
    fields, blocks = split_blocks(lines, ["search_zones"])
    search = read_fields(fields, SEARCH_FIELDS, warnings)
    zones = blocks.get("search_zones", [])
    search["search_zones"] = read_table(zones, ZONE_COLUMNS, ["zone"], warnings)
    return search


def read_positioning(lines: list[Line], warnings: Warnings) -> dict[str, Any]:
    before, blocks = split_blocks(lines, POSITIONING_BLOCKS)
    for line in before:
        if line.text:
            warnings.skipped(line)
    return {key: read_block(blocks.get(key, [])) for key in POSITIONING_BLOCKS}


def read_references(lines: list[Line], warnings: Warnings) -> bool | None:
    key = "references_on_request"
    fields = raw_fields(lines, [key], warnings)
    return read_yes_no(*fields[key], warnings) if key in fields else None


def read_style(lines: list[Line], warnings: Warnings) -> dict[str, Any]:
    fields, blocks = split_blocks(lines, ["style_portrait"])
    style = read_fields(fields, ["style_sources"], warnings)
    style["style_portrait"] = read_block(blocks.get("style_portrait", []))
    return style


def read_profil(path: Path, name: str) -> tuple[dict[str, Any], list[ReadWarning]]:
    """Read `profil.md`, shown to the user as `name`.

    Returns its content and the list of what was skipped. Every key is always
    there: a missing value is None, a missing list is empty.
    """
    warnings = Warnings(name)
    front_matter, body = read_front_matter(read_lines(path, name), warnings)
    sections = split_sections(body, warnings)
    if not sections:
        raise ReadError(
            tr(
                f"{name} : aucune section reconnue. Les titres doivent ressembler à "
                f"« ## {label('identity')} ».",
                f"{name}: no section recognized. The titles must look like "
                f'"## {label("identity")}".',
            )
        )
    for key in SECTIONS:
        if key not in sections and key not in OPTIONAL_SECTIONS | POINTER_SECTIONS:
            warnings.add(
                tr(
                    f"section absente : {quoted(label(key))}",
                    f"missing section: {quoted(label(key))}",
                )
            )

    def lines_of(key: str) -> list[Line]:
        return sections.get(key, [])

    tables = {
        key: read_table(lines_of(key), columns, names, warnings)
        for key, (columns, names) in TABLES.items()
    }
    profil = {
        "front_matter": front_matter,
        "identity": read_identity(lines_of("identity"), warnings),
        "search": read_search(lines_of("search"), warnings),
        "positioning": read_positioning(lines_of("positioning"), warnings),
        "education": read_entries(lines_of("education"), EDUCATION_FIELDS, warnings),
        "skills": tables["skills"],
        "certifications": tables["certifications"],
        "languages": tables["languages"],
        "volunteering": read_entries(
            lines_of("volunteering"), VOLUNTEERING_FIELDS, warnings
        ),
        "references_on_request": read_references(lines_of("references"), warnings),
        "style": read_style(lines_of("style"), warnings),
        "misc": tables["misc"],
    }
    # Sections are not read in the order of the file: the warnings are sorted.
    items = sorted(warnings.items, key=lambda item: item.line or 0)
    return profil, items
