"""Add new entries to the profile files without touching the user's lines (#24).

`uv run update-profil --apply` calls these functions to bring the new
entries of a newer archive into `profil.md`, `experiences.md` and
`projets.md`. They work on the text of a file and return a new text: nothing
here reads or writes a file, and no AI is called.

The rule is that every existing line stays as it is, in the same order. New
content is only inserted: whole entries before an existing entry, table rows
after the last row of a table. Three kinds of lines may change:

- `archive_date` and `reviewed` in the front matter;
- a line that only says there is nothing yet (`N/A`, or the
  "Aucune expérience dans l'archive." line), replaced by the new content.

A file is written in French or in English (#55): a section is found by its title in
both languages, whatever the one of the interface.

When the place to insert is not found, because the user renamed a section
title, nothing is inserted at random: the caller lists the entry in the
report, for the user to add.
"""

import re
from collections.abc import Callable, Sequence

FRONT_MATTER_LIMIT = "---"


def split_lines(text: str) -> list[str]:
    return text.split("\n")


def join_lines(lines: list[str]) -> str:
    return "\n".join(lines)


def front_matter_end(lines: list[str]) -> int:
    """Index of the closing `---` line, or -1 without a front matter."""
    if not lines or lines[0] != FRONT_MATTER_LIMIT:
        return -1
    for index in range(1, len(lines)):
        if lines[index] == FRONT_MATTER_LIMIT:
            return index
    return -1


def set_front_matter(text: str, archive_date: str | None, unreviewed: bool) -> str:
    """Set `archive_date`, and `reviewed: false` when `unreviewed` is True.

    Only the lines of the front matter are read, so a line of the body that
    looks the same is never changed.
    """
    lines = split_lines(text)
    end = front_matter_end(lines)
    for index in range(1, max(end, 1)):
        if lines[index].startswith("archive_date:"):
            lines[index] = f"archive_date: {archive_date or 'null'}"
        elif unreviewed and lines[index].startswith("reviewed:"):
            lines[index] = "reviewed: false"
    return join_lines(lines)


def heading_index(lines: list[str], entry_id: str) -> int:
    """Index of the `### <id> : ...` line of an entry, or -1."""
    title = re.compile(rf"### {re.escape(entry_id)}\s*:")
    for index, line in enumerate(lines):
        if title.match(line):
            return index
    return -1


def insert_entry(
    text: str,
    entry_id: str,
    block: list[str],
    order: Sequence[str],
    is_nothing: Callable[[str], bool],
) -> str:
    """Insert the block of a new entry, at its place in `order`.

    `order` lists every identifier of the new archive, in the order of the
    file. The block goes right before the first entry that follows it in
    `order` and is already in the file. Without one, it goes at the end. A
    file that only says there is nothing yet gets the block in place of that line.
    An entry already in the file is never added twice.
    """
    lines = split_lines(text)
    if heading_index(lines, entry_id) >= 0:
        return text
    position = list(order).index(entry_id) if entry_id in order else len(order)
    for following in order[position + 1 :]:
        index = heading_index(lines, following)
        if index >= 0:
            return join_lines(lines[:index] + block + [""] + lines[index:])
    for index, line in enumerate(lines):
        if is_nothing(line):
            return join_lines(lines[:index] + block + lines[index + 1 :])
    while lines and lines[-1] == "":
        lines.pop()
    return join_lines([*lines, "", *block, ""])


def section_bounds(lines: list[str], titles: Sequence[str]) -> tuple[int, int] | None:
    """First and last index (excluded) of a `## ` section, or None.

    `titles` are the names of the section, one per language.
    """
    headings = [f"## {title}" for title in titles]
    start = next((index for index, line in enumerate(lines) if line in headings), None)
    if start is None:
        return None
    end = start + 1
    while end < len(lines) and not lines[end].startswith("## "):
        end += 1
    return start, end


def table_names(text: str, titles: Sequence[str], columns: int = 2) -> set[str]:
    """The values of the first `columns` cells of a section table, in lowercase.

    Used to skip a skill already in `profil.md`, under any of its names,
    including a row the user added or renamed. The header row, the separator
    row and the source comments are left out.
    """
    lines = split_lines(text)
    bounds = section_bounds(lines, titles)
    if bounds is None:
        return set()
    rows = [line for line in lines[bounds[0] + 1 : bounds[1]] if line.startswith("|")]
    names = set()
    for line in rows[2:]:
        cells = line.strip().strip("|").split("|")[:columns]
        for value in cells:
            value = value.split("<!--")[0].strip().lower()
            if value:
                names.add(value)
    return names


def append_rows(
    text: str,
    titles: Sequence[str],
    header: list[str],
    rows: list[str],
    is_nothing: Callable[[str], bool],
) -> str | None:
    """Add rows at the end of the table of a section of `profil.md`.

    A section with a line that says `N/A` (`is_nothing`) gets the header and the rows in
    place of that line. Returns None when the section, or a place for the
    rows, is not found: nothing is then inserted.
    """
    if not rows:
        return text
    lines = split_lines(text)
    bounds = section_bounds(lines, titles)
    if bounds is None:
        return None
    start, end = bounds
    table = [index for index in range(start + 1, end) if lines[index].startswith("|")]
    if table:
        last = table[-1]
        return join_lines(lines[: last + 1] + rows + lines[last + 1 :])
    for index in range(start + 1, end):
        if is_nothing(lines[index]):
            return join_lines(lines[:index] + header + rows + lines[index + 1 :])
    return None
