"""Tests for the text insertions of `update-profil --apply` (issue #24).

Every value is fictional.
"""

from job_application_agent.markers import is_none
from job_application_agent.profile_update import (
    append_rows,
    insert_entry,
    set_front_matter,
    table_names,
)

FRONT = [
    "---",
    "schema_version: 1",
    "archive_date: 2026-11-16",
    "reviewed: true",
    "---",
]


def entries_file(*ids: str) -> str:
    """A small `experiences.md` with one block per identifier."""
    lines = [*FRONT, "", "> À propos"]
    for entry_id in ids:
        lines += ["", f"### {entry_id} : Entreprise", "", "- Poste (FR) : Analyste"]
    return "\n".join(lines) + "\n"


def never(line: str) -> bool:
    """No line says that the file holds nothing yet."""
    return False


def block(entry_id: str) -> list[str]:
    return [f"### {entry_id} : Nouvelle", "", "- Poste (FR) : Nouveau"]


def is_kept_in_order(old: str, new: str) -> bool:
    """True when every line of `old` is in `new`, unchanged and in order."""
    remaining = iter(new.split("\n"))
    return all(line in remaining for line in old.split("\n"))


# --- Front matter ------------------------------------------------------------


def test_front_matter_gets_the_new_date_and_unreviewed():
    text = set_front_matter(entries_file("a-2024-01"), "2027-04-01", True)
    assert "archive_date: 2027-04-01" in text
    assert "reviewed: false" in text
    assert "reviewed: true" not in text


def test_front_matter_keeps_reviewed_when_nothing_was_added():
    text = set_front_matter(entries_file("a-2024-01"), "2027-04-01", False)
    assert "reviewed: true" in text


def test_front_matter_never_changes_the_body():
    original = entries_file("a-2024-01") + "reviewed: true\narchive_date: x\n"
    text = set_front_matter(original, "2027-04-01", True)
    assert text.endswith("reviewed: true\narchive_date: x\n")


def test_unknown_archive_date_is_null():
    assert "archive_date: null" in set_front_matter(entries_file(), None, False)


# --- Entries -----------------------------------------------------------------


def test_new_entry_goes_before_the_next_one():
    old = entries_file("b-2025-01", "a-2024-01")
    order = ["c-2027-03", "b-2025-01", "a-2024-01"]
    new = insert_entry(old, "c-2027-03", block("c-2027-03"), order, never)
    assert is_kept_in_order(old, new)
    lines = new.split("\n")
    assert lines.index("### c-2027-03 : Nouvelle") < lines.index(
        "### b-2025-01 : Entreprise"
    )
    assert "- Poste (FR) : Nouveau\n\n### b-2025-01" in new


def test_new_entry_in_the_middle():
    old = entries_file("c-2027-01", "a-2024-01")
    order = ["c-2027-01", "b-2025-01", "a-2024-01"]
    new = insert_entry(old, "b-2025-01", block("b-2025-01"), order, never)
    lines = new.split("\n")
    assert (
        lines.index("### c-2027-01 : Entreprise")
        < lines.index("### b-2025-01 : Nouvelle")
        < lines.index("### a-2024-01 : Entreprise")
    )
    assert is_kept_in_order(old, new)


def test_oldest_entry_goes_at_the_end():
    old = entries_file("b-2025-01")
    new = insert_entry(
        old, "a-2020-01", block("a-2020-01"), ["b-2025-01", "a-2020-01"], never
    )
    assert new.endswith("### a-2020-01 : Nouvelle\n\n- Poste (FR) : Nouveau\n")
    assert is_kept_in_order(old, new)


def test_following_entry_deleted_by_the_user_gives_the_end():
    old = entries_file("z-2026-01")
    order = ["c-2027-03", "b-2025-01"]
    new = insert_entry(old, "c-2027-03", block("c-2027-03"), order, never)
    assert new.endswith("- Poste (FR) : Nouveau\n")


def test_empty_file_line_is_replaced():
    old = "\n".join([*FRONT, "", "> À propos", "", "Aucune expérience.", ""])
    new = insert_entry(
        old,
        "a-2027-01",
        block("a-2027-01"),
        ["a-2027-01"],
        lambda line: line == "Aucune expérience.",
    )
    assert "Aucune expérience." not in new
    assert "### a-2027-01 : Nouvelle" in new


def test_entry_already_in_the_file_is_not_added_twice():
    old = entries_file("a-2024-01")
    new = insert_entry(old, "a-2024-01", block("a-2024-01"), ["a-2024-01"], never)
    assert new == old


def test_two_new_entries_keep_the_archive_order():
    order = ["d-2027-06", "c-2027-03", "a-2024-01"]
    text = entries_file("a-2024-01")
    for entry_id in ("c-2027-03", "d-2027-06"):
        text = insert_entry(text, entry_id, block(entry_id), order, never)
    lines = text.split("\n")
    assert (
        lines.index("### d-2027-06 : Nouvelle")
        < lines.index("### c-2027-03 : Nouvelle")
        < lines.index("### a-2024-01 : Entreprise")
    )


# --- Table rows --------------------------------------------------------------

PROFIL = "\n".join(
    [
        *FRONT,
        "",
        "## 6. Compétences",
        "",
        "| Compétence (FR) | Compétence (EN) | Mise en avant |",
        "| --- | --- | --- |",
        "| SQL | SQL | oui |",
        "",
        "## 7. Certifications",
        "",
        "aucun",
        "",
        "## 8. Projets",
        "",
    ]
)
HEADER = ["| Nom | Organisme |", "| --- | --- |"]


def test_rows_go_after_the_last_row_of_the_table():
    new = append_rows(
        PROFIL, ("6. Compétences",), HEADER, ["| dbt | dbt | non |"], is_none
    )
    assert "| SQL | SQL | oui |\n| dbt | dbt | non |\n\n## 7." in new
    assert is_kept_in_order(PROFIL, new)


def test_lone_none_line_gets_the_header_and_rows():
    new = append_rows(
        PROFIL, ("7. Certifications",), HEADER, ["| Azure | Microsoft |"], is_none
    )
    assert "## 7. Certifications\n\n| Nom | Organisme |\n| --- | --- |\n| Azure" in new
    assert "\naucun\n" not in new


def test_renamed_section_inserts_nothing():
    renamed = PROFIL.replace("## 6. Compétences", "## Mes compétences")
    assert (
        append_rows(renamed, ("6. Compétences",), HEADER, ["| dbt |"], is_none) is None
    )


def test_section_without_table_nor_none_inserts_nothing():
    text = PROFIL.replace("aucun", "Voir mon site.")
    assert (
        append_rows(text, ("7. Certifications",), HEADER, ["| Azure |"], is_none)
        is None
    )


def test_no_rows_changes_nothing():
    assert append_rows(PROFIL, ("6. Compétences",), HEADER, [], is_none) == PROFIL


# --- Names already in a table (issue #75) ------------------------------------


SKILLS_LINES = [
    "## 6. Compétences",
    "",
    "| Compétence (FR) | Compétence (EN) | Mise en avant |",
    "|---|---|---|",
    "| Statistiques | Statistics | non <!-- src: linkedin, Skills.csv --> |",
    "| PySpark | PySpark | non <!-- src: ai, trouvée dans x --> |",
    "",
    "## 7. Certifications",
    "",
    "| Certification | Organisme |",
    "|---|---|",
    "| Azure | Microsoft |",
]
SKILLS_TEXT = "\n".join(SKILLS_LINES)


def test_table_names_read_both_names_in_lowercase():
    assert table_names(SKILLS_TEXT, ("6. Compétences",)) == {
        "statistiques",
        "statistics",
        "pyspark",
    }


def test_table_names_of_a_missing_section_is_empty():
    assert table_names(SKILLS_TEXT, ("Mes compétences",)) == set()
