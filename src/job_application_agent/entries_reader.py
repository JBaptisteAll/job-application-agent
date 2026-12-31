"""Read `experiences.md` and `projets.md`, without AI (issue #27).

This module is the reverse of `entries_writer`. The rules shared with
`profil.md` (comments, placeholders, front matter, warnings) are in
`profile_reader`. The rules of these two files are:

- an entry with `Visible : non` (or `no`) is left out. When the answer is not
  understood, the entry is left out too, with a warning: nothing the user
  meant to hide is ever shown;
- a bullet point that holds `[XX ?]` or `[INVISIBLE]`, in French
  or in English, is left out in both languages;
- in a project summary, only the sentence that holds `[XX ?]` is left
  out;
- what `[XX ?]` leaves out is listed for the user, once for both
  languages (#127);
- `Exclusions` lists the words that no document may hold (#106). The line
  is optional and may be anywhere in the entry, except inside the full text,
  where LinkedIn may use the same word;
- the former labels `Afficher` and `À ne pas citer` are still read (#55);
- the full text is kept to check the facts of the texts written by the AI.
  It is never copied into a document.

An entry without an identifier stops the reading: the next steps choose the
experiences, points and projects by their identifiers.
"""

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from job_application_agent.identifiers import experience_id, project_id
from job_application_agent.labels import LABEL_FORMS, label, label_key
from job_application_agent.language import tr
from job_application_agent.markers import (
    HIDDEN,
    MISSING_FIGURE,
    has_placeholder,
    is_empty,
    is_hidden,
    normalized,
)
from job_application_agent.profile_reader import (
    FIELD,
    HEADING,
    SENTENCE_LIMIT,
    Line,
    ReadError,
    ReadWarning,
    Warnings,
    quoted,
    raw_fields,
    read_block,
    read_choice,
    read_front_matter,
    read_lines,
    read_value,
    read_yes_no,
)

EXPERIENCE_FIELDS = [
    "job_title_fr",
    "job_title_en",
    "location_fr",
    "location_en",
    "start",
    "end",
]
EXPERIENCE_BLOCKS = ["full_text", "bullets"]
PROJECT_FIELDS = ["name_fr", "name_en", "start", "end", "url", "stack"]
PROJECT_BLOCKS = ["full_text", "summary_fr", "summary_en"]

ENTRY_TITLE = re.compile(r"`?(?P<id>[a-z0-9]+(?:-[a-z0-9]+)*)`?\s*:\s*(?P<name>.*)")
BLOCK_TITLE = re.compile(r"\s*\*\*(?P<label>[^*]+?)\s*:?\s*\*\*\s*:?\s*(?P<text>.*)")
BULLET = re.compile(
    r"\s*[-*+]\s+`?b(?P<number>\d+)`?\s*(?P<language>FR|EN)\s*:\s*(?P<text>.*)",
    re.IGNORECASE,
)
LIST_ITEM = re.compile(r"\s*[-*+]\s+(?P<text>.*)")
RULE = re.compile(r"\s*([-*_])(\s*\1){2,}\s*")
STACK_LIMIT = re.compile(r"[·•,|]")
# Not the comma: "en lien avec le CTO, puis le CEO" is one detail.
DETAIL_LIMIT = re.compile(r"[;|]")


@dataclass
class Entry:
    """An entry as written by the user: its title and the lines below it."""

    title: Line
    id: str
    name: str
    lines: list[Line] = field(default_factory=list)


@dataclass
class Content:
    """The lines of an entry, sorted by what they hold."""

    fields: list[Line] = field(default_factory=list)
    blocks: dict[str, list[Line]] = field(default_factory=dict)
    # The `Visible` line, if any.
    show: Line | None = None
    # What no document may hold.
    do_not_cite: list[str] = field(default_factory=list)


# --- The file, cut into entries -----------------------------------------------


def found_fields(lines: list[Line], keys: list[str]) -> dict[str, str]:
    """The known `- Label : value` lines, up to the next `### ` title."""
    found: dict[str, str] = {}
    for line in lines:
        heading = HEADING.fullmatch(line.text)
        if heading and heading["level"] == "###":
            break
        match = FIELD.fullmatch(line.text)
        key = label_key(match["label"], keys) if match else None
        if match and key:
            found.setdefault(key, match["value"])
    return found


def split_entries(
    lines: list[Line], keys: list[str], example: Any, warnings: Warnings
) -> list[Entry]:
    """Every entry of the file, with its identifier.

    A `### ` title that is followed by no known field belongs to the text
    around it: a LinkedIn description may hold one. `example` builds the
    identifier proposed when an entry has none, from its name and start date.
    """
    entries: list[Entry] = []
    for index, line in enumerate(lines):
        heading = HEADING.fullmatch(line.text)
        if heading and heading["level"] == "###":
            fields = found_fields(lines[index + 1 :], keys)
            match = ENTRY_TITLE.fullmatch(heading["title"])
            if match and fields:
                entries.append(Entry(line, match["id"], match["name"]))
                continue
            if match:
                warnings.add(
                    tr(
                        "titre sans aucun champ en dessous, lu comme du texte : "
                        f"{quoted(line.text)}",
                        "title with no field below, read as plain text: "
                        f"{quoted(line.text)}",
                    ),
                    line,
                )
            elif len(fields) > 1:
                name = heading["title"].strip(": ")
                start = read_value(fields.get("start", ""))
                raise ReadError(
                    tr(
                        f"{warnings.file}, ligne {line.number} : cette entrée n'a "
                        f"pas d'identifiant : {quoted(line.text)}. Écris par "
                        f"exemple « ### {example(name, start)} : {name} ».",
                        f"{warnings.file}, line {line.number}: this entry has no "
                        f"identifier: {quoted(line.text)}. Write for example "
                        f'"### {example(name, start)}: {name}".',
                    )
                )
        if entries:
            entries[-1].lines.append(line)
        elif line.text and not line.text.lstrip().startswith(">"):
            empty = LABEL_FORMS["no_experience"] | LABEL_FORMS["no_project"]
            if normalized(line.text) not in empty:
                warnings.skipped(line)
    return entries


def is_common_word(text: str) -> bool:
    """`Exclusions`, not the former `À ne pas citer`, which nobody else writes."""
    return normalized(text).strip("*_ ") == normalized(label("do_not_cite"))


def split_content(entry: Entry, blocks: list[str], warnings: Warnings) -> Content:
    """The field lines of an entry, its blocks of text, and its two user lines.

    `Visible` and `Exclusions` are looked for in the whole entry, so they work
    even when the user moved them below a text. `Exclusions` may be written
    several times. Inside the full text, copied from LinkedIn, the word may come
    from the text itself: the user is told to move the line. A horizontal rule
    between two entries is ignored.
    """
    content = Content()
    current = content.fields
    block = None
    for line in entry.lines:
        if RULE.fullmatch(line.text):
            continue
        match = FIELD.fullmatch(line.text)
        if content.show is None and match and label_key(match["label"], ["show"]):
            content.show = line
            continue
        if match and label_key(match["label"], ["do_not_cite"]):
            if block == "full_text" and is_common_word(match["label"]):
                warnings.add(
                    tr(
                        "« Exclusions » dans le texte complet, lu comme du texte : "
                        "place cette ligne sous « Visible » pour l'appliquer",
                        '"Exclusions" inside the full text, read as plain text: '
                        'move this line below "Visible" to apply it',
                    ),
                    line,
                )
                current.append(line)
                continue
            content.do_not_cite += read_details(match["value"])
            continue
        title = BLOCK_TITLE.fullmatch(line.text)
        key = label_key(title["label"], blocks) if title else None
        if title and key and key not in content.blocks:
            block = key
            current = content.blocks[key] = [Line(line.number, title["text"])]
        else:
            current.append(line)
    return content


def is_shown(show: Line | None, warnings: Warnings) -> bool:
    """Whether an entry may be used. It may when the line is missing or empty."""
    match = FIELD.fullmatch(show.text) if show else None
    if show is None or match is None:
        return True
    value = match["value"]
    if is_hidden(value):
        return False
    if is_empty(value):
        return True
    answer = read_yes_no(value, show, warnings)
    if answer is None:
        warnings.add(
            tr(
                "entrée masquée, car « Visible » n'est pas compris",
                'entry hidden, because "Visible" is not understood',
            ),
            show,
        )
    return answer is True


# --- The content of an entry --------------------------------------------------


def read_bullets(lines: list[Line], warnings: Warnings) -> list[dict[str, Any]]:
    """The bullet point bank: `[{"id": "b1", "fr": "...", "en": "..."}]`.

    A line right below a point, and which is not a list item, is the end of
    this point. A version not filled in yet gives None.
    """
    points: dict[int, dict[str, str]] = {}
    first_lines: dict[tuple[int, str], Line] = {}
    unnumbered: list[Line] = []
    current: tuple[int, str] | None = None
    for line in lines:
        match = BULLET.fullmatch(line.text)
        item = LIST_ITEM.fullmatch(line.text)
        if match:
            number, language = int(match["number"]), match["language"].lower()
            versions = points.setdefault(number, {})
            current = None
            if language in versions:
                warnings.add(
                    tr(
                        f"point en double, ignoré : « b{number} {language.upper()} »",
                        f'point written twice, skipped: "b{number} {language.upper()}"',
                    ),
                    line,
                )
            else:
                versions[language] = match["text"]
                current = (number, language)
                first_lines[current] = line
        elif not line.text:
            current = None
        elif item:
            current = None
            if not is_empty(item["text"]):
                unnumbered.append(line)
        elif current:
            number, language = current
            points[number][language] += f" {line.text.strip()}"
        elif not is_empty(line.text):
            warnings.skipped(line)

    for number, versions in points.items():
        for language in ("fr", "en"):
            if has_placeholder(versions.get(language, ""), [MISSING_FIGURE]):
                line = first_lines[number, language]
                warnings.missing_figure(versions[language], line)
                break

    free = max(points, default=0) + 1
    for line in unnumbered:
        warnings.add(
            tr(
                f"point sans identifiant, ignoré : {quoted(line.text)}. Écris par "
                f"exemple « - `b{free}` FR : … » puis « - `b{free}` EN : … »",
                f"point without identifier, skipped: {quoted(line.text)}. Write for "
                f'example "- `b{free}` FR: …" then "- `b{free}` EN: …"',
            ),
            line,
        )
    return [
        {
            "id": f"b{number}",
            "fr": read_value(versions.get("fr", "")),
            "en": read_value(versions.get("en", "")),
        }
        for number, versions in points.items()
        if not any(is_left_out(text) for text in versions.values())
        and any(read_value(text) for text in versions.values())
    ]


def is_left_out(text: str) -> bool:
    """Whether one version of a point removes the point in both languages."""
    return has_placeholder(text, [MISSING_FIGURE, HIDDEN]) or is_hidden(text)


def list_missing_figures(content: Content, warnings: Warnings) -> None:
    """The sentences that `[XX ?]` leaves out of a project summary.

    Both languages say the same facts: the English ones are listed only when
    the French summary has none.
    """
    for key in ("summary_fr", "summary_en"):
        lines = content.blocks.get(key, [])
        if any(has_placeholder(line.text, [HIDDEN]) for line in lines):
            continue
        found = [
            (sentence, line)
            for line in lines
            for sentence in SENTENCE_LIMIT.split(line.text)
            if has_placeholder(sentence, [MISSING_FIGURE])
        ]
        for sentence, line in found:
            warnings.missing_figure(sentence, line)
        if found:
            return


def read_stack(text: str) -> list[str]:
    """`"Python · SQL"` gives `["Python", "SQL"]`."""
    tools = [read_value(tool) for tool in STACK_LIMIT.split(text)]
    return [tool for tool in tools if tool]


def read_details(text: str) -> list[str]:
    """`"CTO ; budget de l'équipe"` gives `["CTO", "budget de l'équipe"]`."""
    details = [read_value(detail) for detail in DETAIL_LIMIT.split(text)]
    return [detail for detail in details if detail]


def read_experience(entry: Entry, warnings: Warnings) -> dict[str, Any] | None:
    """One experience, or None when it is not shown."""
    content = split_content(entry, EXPERIENCE_BLOCKS, warnings)
    if not is_shown(content.show, warnings):
        return None
    if is_hidden(entry.name):
        hidden_name(entry, warnings)
        return None
    fields = raw_fields(content.fields, EXPERIENCE_FIELDS, warnings)
    return {
        "id": entry.id,
        "company": read_value(entry.name),
        **{
            key: read_choice(key, read_value(text_of(fields, key)))
            for key in EXPERIENCE_FIELDS
        },
        "do_not_cite": content.do_not_cite,
        "full_text": read_block(content.blocks.get("full_text", [])),
        "bullets": read_bullets(content.blocks.get("bullets", []), warnings),
    }


def read_project(entry: Entry, warnings: Warnings) -> dict[str, Any] | None:
    """One project, or None when it is not shown."""
    content = split_content(entry, PROJECT_BLOCKS, warnings)
    if not is_shown(content.show, warnings):
        return None
    fields = raw_fields(content.fields, PROJECT_FIELDS, warnings)
    names = [entry.name, text_of(fields, "name_fr"), text_of(fields, "name_en")]
    if any(is_hidden(name) for name in names):
        hidden_name(entry, warnings)
        return None
    project: dict[str, Any] = {"id": entry.id}
    for key in PROJECT_FIELDS:
        text = text_of(fields, key)
        project[key] = (
            read_stack(text) if key == "stack" else read_choice(key, read_value(text))
        )
    project["do_not_cite"] = content.do_not_cite
    for key in PROJECT_BLOCKS:
        project[key] = read_block(content.blocks.get(key, []))
    list_missing_figures(content, warnings)
    return project


def text_of(fields: dict[str, tuple[str, Line]], key: str) -> str:
    return fields[key][0] if key in fields else ""


def hidden_name(entry: Entry, warnings: Warnings) -> None:
    warnings.add(
        tr(
            f"entrée masquée, car son nom est {HIDDEN}",
            f"entry hidden, because its name is {HIDDEN}",
        ),
        entry.title,
    )


# --- The whole file -----------------------------------------------------------


def read_file(
    path: Path, name: str, keys: list[str], example: Any, read_entry: Any
) -> tuple[dict[str, Any], list[dict[str, Any]], list[ReadWarning]]:
    warnings = Warnings(name)
    front_matter, body = read_front_matter(read_lines(path, name), warnings)
    entries: list[dict[str, Any]] = []
    known: set[str] = set()
    for entry in split_entries(body, [*keys, "show", "do_not_cite"], example, warnings):
        if entry.id in known:
            warnings.add(
                tr(
                    f"identifiant en double, entrée ignorée : « {entry.id} »",
                    f'identifier used twice, entry skipped: "{entry.id}"',
                ),
                entry.title,
            )
            continue
        known.add(entry.id)
        content = read_entry(entry, warnings)
        if content is not None:
            entries.append(content)
    items = sorted(warnings.items, key=lambda item: item.line or 0)
    return front_matter, entries, items


def read_experiences(
    path: Path, name: str
) -> tuple[dict[str, Any], list[dict[str, Any]], list[ReadWarning]]:
    """Read `experiences.md`, shown to the user as `name`.

    Returns its front matter, the experiences to show in the order of the
    file, and the list of what was skipped.
    """
    return read_file(
        path,
        name,
        EXPERIENCE_FIELDS,
        experience_id,
        read_experience,
    )


def read_projects(
    path: Path, name: str
) -> tuple[dict[str, Any], list[dict[str, Any]], list[ReadWarning]]:
    """Read `projets.md`. Same result as `read_experiences`, for projects."""
    return read_file(
        path, name, PROJECT_FIELDS, lambda title, _: project_id(title), read_project
    )
