"""Change the language of the profile files (issue #55).

`/init-profil` asks for the interface language first, every time. When a profile
exists and the answer is another language, `init-profil --language` calls this
module: the messages and the three profile files change together.

Only the words of the tool change: section titles, labels, fixed choices, the
"About this file" text and the marks written before #55. Nothing written or
corrected by the user is translated: the files are read in both languages.

Three rules protect the profile:

- a word is replaced only where the reading looks for it, never in a text;
- the new files are read again and compared with the former ones. If a single
  value differs, nothing is written;
- the former files are copied in `user_data/backups/` first.

No AI is called here.
"""

import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from job_application_agent import entries_writer, profile_reader, profile_writer
from job_application_agent.entries_reader import (
    BLOCK_TITLE,
    ENTRY_TITLE,
    EXPERIENCE_BLOCKS,
    EXPERIENCE_FIELDS,
    PROJECT_BLOCKS,
    PROJECT_FIELDS,
    read_experiences,
    read_projects,
)
from job_application_agent.labels import (
    CHOICES,
    LABEL_FORMS,
    LABELS,
    PRESENT_TEXT,
    choice_name,
    choice_value,
    colon,
    label,
    label_key,
    yes_no,
)
from job_application_agent.language import (
    Text,
    current_language,
    front_matter_language,
    set_language,
    tr,
)
from job_application_agent.markers import (
    FORMS,
    NONE,
    PLACEHOLDERS,
    is_none,
    normalized,
)
from job_application_agent.paths import (
    BACKUPS_FOLDER,
    EXPERIENCES_PATH,
    PROFIL_PATH,
    PROJECTS_PATH,
)
from job_application_agent.profile_reader import ReadError, read_profil

PROFILE_PATHS = [PROFIL_PATH, EXPERIENCES_PATH, PROJECTS_PATH]
ABOUT_TITLE = Text("À propos de ce fichier", "About this file")

_FIELD = re.compile(
    r"(?P<start>\s*[-*+]\s+)(?P<label>[^:]+?)\s*:(?P<space>\s*)(?P<value>.*)"
)
_BULLET = re.compile(r"(?P<start>\s*[-*+]\s+`?b\d+`?\s*(?:FR|EN))\s*:\s*(?P<text>.*)")
_CELL_LIMIT = re.compile(r"(?<!\\)\|")
_FOUND_IN = re.compile(r"<!-- src: ai, (?:trouvée dans|found in) (.*?) -->")
_POINTER = re.compile(r"(?:Voir|See) \[`(?P<file>[\w.]+)`\]\((?P=file)\)\.")

# The fields read in each section of `profil.md`, and the titles of its blocks.
SECTION_FIELDS = {
    "identity": profile_reader.IDENTITY_FIELDS,
    "search": profile_reader.SEARCH_FIELDS,
    "education": profile_reader.EDUCATION_FIELDS,
    "volunteering": profile_reader.VOLUNTEERING_FIELDS,
    "references": ["references_on_request"],
    "style": ["style_sources"],
}
SECTION_BLOCKS = {
    "search": ["search_zones"],
    "positioning": profile_reader.POSITIONING_BLOCKS,
    "style": ["style_portrait"],
}
SECTION_TABLES = {
    "search": profile_reader.ZONE_COLUMNS,
    **{key: columns for key, (columns, _) in profile_reader.TABLES.items()},
}


class SwitchError(Exception):
    """The language cannot be changed: a plain message for the user."""


# --- One value --------------------------------------------------------------------------


def split_comment(text: str) -> tuple[str, str]:
    """A line in two parts: its text, and the `<!-- src: ... -->` at its end."""
    start, end = text.find("<!--"), len(text.rstrip()) - len("-->")
    if start < 0 or not text.startswith("-->", end) or end < start + len("<!--"):
        return text, ""
    start = len(text[:start].rstrip())
    return text[:start], text[start:]


def new_marks(text: str) -> str:
    """The marks written before #55 replaced by the common ones."""
    for mark in PLACEHOLDERS:
        for former in FORMS[mark][1:]:
            text = text.replace(former, mark)
    return text


def new_value(key: str, value: str) -> str:
    """A value in the current language, when it is a word of the tool."""
    text, end = split_comment(value)
    bare = text.strip()
    new = new_marks(bare)
    if bare and is_none(bare):
        new = NONE
    elif key in ("references_on_request", "featured", "show"):
        if normalized(bare) in LABEL_FORMS["yes"] | LABEL_FORMS["no"]:
            new = yes_no(normalized(bare) in LABEL_FORMS["yes"])
    elif key == "end" and normalized(bare) in map(normalized, PRESENT_TEXT.versions()):
        new = str(PRESENT_TEXT)
    elif key == "cause":
        causes = profile_writer.CAUSES.values()
        new = next((str(cause) for cause in causes if bare in cause.versions()), new)
    elif key in CHOICES:
        new = ", ".join(new_choice(key, item) for item in bare.split(","))
    return value if new == bare else text.replace(bare, new, 1) + end


def new_choice(key: str, item: str) -> str:
    value = choice_value(key, item)
    return new_marks(item.strip()) if value is None else choice_name(key, value)


def new_field(line: str, keys: list[str]) -> str | None:
    """`- Label : value` in the current language, or None for another line."""
    match = _FIELD.fullmatch(line)
    key = label_key(match["label"], keys) if match else None
    if match is None or key is None:
        return None
    value = new_value(key, match["value"])
    return f"{match['start']}{label(key)}{tr(' :', ':')}{match['space']}{value}"


def new_title(line: str, keys: list[str]) -> str | None:
    """`### Label <!-- src -->` or `## Label`, or None for another title."""
    match = re.fullmatch(r"(#{2,3}\s+)(.*?)(\s*(?:<!--.*-->)?\s*)", line)
    key = label_key(match[2], keys) if match else None
    return f"{match[1]}{label(key)}{match[3]}" if match and key else None


def new_row(line: str, columns: list[str], order: list[str]) -> str:
    """A table row. The title row fills `order`, used by the rows below."""
    parts = _CELL_LIMIT.split(line)
    # `| a | b |` gives an empty text before the first cell and after the last.
    first = 1 if not parts[0].strip() else 0
    last = len(parts) - (1 if not parts[-1].strip() else 0)
    cells = parts[first:last]
    if not order:
        keys = [label_key(cell, columns) for cell in cells]
        if set(keys) != set(columns) or len(keys) != len(columns):
            order += columns
            return line
        order += [key for key in keys if key]
        new = [
            cell.replace(cell.strip(), label(key), 1)
            for cell, key in zip(cells, order, strict=True)
        ]
    elif len(cells) != len(order) or set(line) <= set("|-: "):
        return line
    else:
        new = [new_value(key, cell) for key, cell in zip(order, cells, strict=True)]
    return "|".join([*parts[:first], *new, *parts[last:]])


# --- One file ---------------------------------------------------------------------------


def new_header(lines: list[str], about: Text) -> tuple[list[str], int]:
    """The front matter and the "About this file" text, and where they end."""
    end = next(
        (index for index, line in enumerate(lines[1:], 1) if line.strip() == "---"), 0
    )
    front = f"interface_language: {current_language()}"
    header = [
        front if line.startswith("interface_language:") else line
        for line in lines[: end + 1]
    ]
    if end and front not in header:
        header.insert(end, front)
    start = end + 1
    while start < len(lines) and not lines[start].strip():
        start += 1
    stop = start
    while stop < len(lines) and lines[stop].startswith(">"):
        stop += 1
    header += lines[end + 1 : start]
    titles = [f"> **{title}**" for title in ABOUT_TITLE.versions()]
    if stop > start and lines[start].strip() in titles:
        return [*header, *str(about).split("\n")], stop
    return header, start


def switch_profil(lines: list[str]) -> Iterator[str]:
    """The sections of `profil.md`."""
    section = ""
    in_text = False
    order: list[str] = []
    # A label is only read once per entry: the next ones belong to a long text.
    seen: set[str] = set()
    for line in lines:
        if line.startswith("## "):
            section = profile_reader.section_key(split_comment(line[3:])[0]) or ""
            in_text, order, seen = False, [], set()
            yield new_title(line, [section] if section else []) or line
            continue
        title = None
        if line.startswith("### "):
            blocks = [key for key in SECTION_BLOCKS.get(section, []) if key not in seen]
            title = new_title(line, blocks)
            if title:
                in_text = section != "search"
                seen.update(
                    key for key in blocks if title.startswith(f"### {label(key)}")
                )
            elif not in_text:
                seen = set()
        columns = SECTION_TABLES.get(section)
        pointer = _POINTER.fullmatch(line.strip())
        if title:
            yield title
        elif in_text:
            yield new_marks(line)
        elif pointer and section in profile_reader.POINTER_SECTIONS:
            yield profile_writer.see_file(pointer["file"])
        elif columns and line.lstrip().startswith("|"):
            yield new_row(line, columns, order)
        elif line.strip() and is_none(line):
            yield NONE
        else:
            keys = [key for key in SECTION_FIELDS.get(section, []) if key not in seen]
            match = _FIELD.fullmatch(line)
            key = label_key(match["label"], keys) if match else None
            seen.update([key] if key else [])
            yield new_field(line, keys) or new_marks(line)


def has_field(lines: list[str], keys: list[str]) -> bool:
    """Whether a `### ` title starts an entry: a known field is below it."""
    for line in lines:
        if line.startswith("### "):
            return False
        match = _FIELD.fullmatch(line)
        if match and label_key(match["label"], [*keys, "show", "do_not_cite"]):
            return True
    return False


def switch_entries(
    lines: list[str], fields: list[str], blocks: list[str]
) -> Iterator[str]:
    """The entries of `experiences.md` or `projets.md`."""
    block = ""
    seen: set[str] = set()
    for index, line in enumerate(lines):
        empty = LABEL_FORMS["no_experience"] | LABEL_FORMS["no_project"]
        if normalized(line) in empty and not seen:
            key = label_key(line, ["no_experience", "no_project"])
            yield label(key) if key else line
            continue
        heading = re.fullmatch(r"###\s+(.*)", line)
        entry = ENTRY_TITLE.fullmatch(heading[1]) if heading else None
        if entry and has_field(lines[index + 1 :], fields):
            block, seen = "", set()
            yield f"### {entry['id']}{colon()}{entry['name']}"
            continue
        user_line = new_field(line, ["show", "do_not_cite"])
        title = BLOCK_TITLE.fullmatch(split_comment(line)[0])
        key = label_key(title["label"], blocks) if title else None
        bullet = _BULLET.fullmatch(line)
        if key and key not in seen:
            block = key
            seen.add(key)
            old = title["label"] if title else ""
            yield line.replace(old, label(key), 1)
        elif block == "full_text":
            # Copied from LinkedIn, except a line that the user added below.
            former = line.lstrip(" -*+").startswith(("Afficher", "À ne pas citer"))
            if user_line and former:
                yield user_line
            else:
                yield NONE if line.strip() and is_none(line) else line
        elif user_line:
            yield user_line
        elif not block:
            field = new_field(line, fields)
            yield new_marks(line) if field is None else field
        elif bullet:
            yield f"{bullet['start']}{colon()}{new_marks(bullet['text'])}"
        else:
            yield NONE if line.strip() and is_none(line) else new_marks(line)


def switch_text(path: Path, text: str) -> str:
    """The whole text of one profile file, in the current language."""
    lines = text.split("\n")
    about, switch = {
        PROFIL_PATH: (profile_writer.ABOUT, switch_profil),
        EXPERIENCES_PATH: (
            entries_writer.ABOUT_EXPERIENCES,
            lambda body: switch_entries(body, EXPERIENCE_FIELDS, EXPERIENCE_BLOCKS),
        ),
        PROJECTS_PATH: (
            entries_writer.ABOUT_PROJECTS,
            lambda body: switch_entries(body, PROJECT_FIELDS, PROJECT_BLOCKS),
        ),
    }[path]
    header, start = new_header(lines, about)
    where = tr(r"<!-- src: ai, trouvée dans \1 -->", r"<!-- src: ai, found in \1 -->")
    body = [_FOUND_IN.sub(where, line) for line in switch(lines[start:])]
    return "\n".join([*header, *body])


# --- The three files --------------------------------------------------------------------


READERS: dict[Path, Callable[[Path, str], tuple[Any, ...]]] = {
    PROFIL_PATH: read_profil,
    EXPERIENCES_PATH: read_experiences,
    PROJECTS_PATH: read_projects,
}


def content(path: Path, text: str) -> tuple[Any, ...]:
    """What the next steps read in a file, whatever its language."""
    with TemporaryDirectory() as folder:
        copy = Path(folder) / path.name
        copy.write_text(text, encoding="utf-8")
        *values, warnings = READERS[path](copy, path.as_posix())
    front = values[0].get("front_matter", values[0])
    front.pop("interface_language", None)
    return *values, [(item.missing_figure, item.line is None) for item in warnings]


def written_language(texts: dict[Path, str]) -> str | None:
    """The language of the profile files, or None when they are mixed.

    The header may have been changed by hand: the section titles are read too.
    """
    found = {front_matter_language(text) or "fr" for text in texts.values()}
    for line in texts.get(PROFIL_PATH, "").splitlines():
        for key in profile_reader.SECTIONS:
            french, english = LABELS[key].versions()
            if french != english and line in (f"## {french}", f"## {english}"):
                found.add("fr" if line == f"## {french}" else "en")
    return found.pop() if len(found) == 1 else None


@dataclass
class Switched:
    """What the change of language did."""

    changed: bool
    backup: Path | None = None


def switch_language(language: str, root: Path = Path(".")) -> Switched:
    """Write the profile files in `language`, after a copy of the former ones."""
    paths = [path for path in PROFILE_PATHS if (root / path).exists()]
    # Some editors on Windows add an invisible mark (BOM) at the start.
    texts = {path: (root / path).read_text(encoding="utf-8-sig") for path in paths}
    if written_language(texts) == language:
        return Switched(changed=False)
    former = current_language()
    set_language(language)
    try:
        new = {path: switch_text(path, text) for path, text in texts.items()}
        before = {path: content(path, text) for path, text in texts.items()}
        after = {path: content(path, text) for path, text in new.items()}
    except ReadError as error:
        raise SwitchError(
            tr(
                f"{error}\nAucun fichier n'a été modifié.",
                f"{error}\nNo file was changed.",
            )
        ) from None
    different = [path.as_posix() for path in paths if before[path] != after[path]]
    if different:
        listed = ", ".join(different)
        set_language(former)
        raise SwitchError(
            tr(
                f"La langue n'a pas pu être changée sans modifier tes informations : "
                f"{listed}. Aucun fichier n'a été modifié.",
                "The language could not be changed without changing your "
                f"information: {listed}. No file was changed.",
            )
        )
    backup = root / BACKUPS_FOLDER / datetime.now().strftime("%Y-%m-%d_%Hh%M-%S")
    backup.mkdir(parents=True, exist_ok=True)
    for path in paths:
        (backup / path.name).write_bytes((root / path).read_bytes())
    for path, text in new.items():
        (root / path).write_text(text, encoding="utf-8")
    return Switched(changed=True, backup=backup.relative_to(root))
