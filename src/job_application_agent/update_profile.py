"""Bring a newer LinkedIn archive into the profile: `uv run update-profil`.

This is the first step of the `/update-profil` Claude Code skill (issue #24).
It reads the most recent archive of `user_data/linkedin_export/`, compares it
with the copy saved by `write-profile` (`user_data/archive_snapshot.json`),
and writes three work files:

- `profile_data.json`: the new profile data, in the shape of `init-profil`,
  so that `check-texts` knows the identifiers of the new entries;
- `update_changes.json`: what the AI has to write (texts of the new
  experiences, projects and skills, suggestions for changed descriptions);
- `update_report.md`: the report for the user.

Nothing here changes `profil.md`, `experiences.md` or `projets.md`: new
entries are only added by `uv run update-profil --apply`, once the AI texts
are written and checked. `--apply` also adds the skills found in the texts
of the new entries (issue #75), unless the skills table already has them. No AI is called here.
"""

import argparse
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from job_application_agent.archive import read_archive
from job_application_agent.console import use_utf8_output
from job_application_agent.contact import CONTACT_FIELDS, restore_contact
from job_application_agent.document_checks import same_name
from job_application_agent.entries_writer import (
    allowed_skills,
    experience_entry,
    project_entry,
)
from job_application_agent.found_skills import sort_found_skills
from job_application_agent.init_profile import (
    InitError,
    check_archive,
    find_latest_archive,
    save_profile_data,
    write_json,
)
from job_application_agent.labels import (
    LABEL_FORMS,
    LABELS,
    PRESENT_TEXT,
    colon,
    yes_no,
)
from job_application_agent.language import Text, tr, use_interface_language
from job_application_agent.markers import NONE, is_none, normalized
from job_application_agent.paths import (
    AI_TEXTS_PATH,
    ARCHIVE_CONTACT_PATH,
    ARCHIVE_FOLDER,
    EXPERIENCES_PATH,
    PROFIL_PATH,
    PROFILE_DATA_PATH,
    PROJECTS_PATH,
    SNAPSHOT_PATH,
    UPDATE_CHANGES_PATH,
    UPDATE_REPORT_PATH,
)
from job_application_agent.profile_compare import (
    CHANGED,
    MISSING,
    NEW,
    Change,
    compare_profiles,
)
from job_application_agent.profile_data import (
    archive_date_from_name,
    build_profile_data,
)
from job_application_agent.profile_update import (
    append_rows,
    heading_index,
    insert_entry,
    set_front_matter,
    split_lines,
    table_names,
)
from job_application_agent.profile_writer import (
    cell,
    header,
    row,
    src_found,
    src_linkedin,
    src_of,
)
from job_application_agent.write_profile import save_snapshot

# New entries of these sections are added to the profile files by `--apply`.
# New entries of the other sections are listed, for the user to add.
ADDED_SECTIONS = ["experiences", "projects", "certifications", "skills"]

# Fields whose change leaves the AI texts of an entry out of date: the AI
# writes suggestions from the new text, shown in the report.
SUGGESTION_FIELDS = {("experiences", "description"), ("projects", "description")}

SECTION_TITLES = {
    "identity": LABELS["identity"],
    "summary": LABELS["positioning"],
    "experiences": LABELS["experiences"],
    "education": LABELS["education"],
    "skills": LABELS["skills"],
    "certifications": LABELS["certifications"],
    "projects": LABELS["projects"],
    "languages": LABELS["languages"],
    "volunteering": LABELS["volunteering"],
    "references_on_request": LABELS["references"],
}

ENTRY_NAMES = {
    "experiences": Text("Expérience", "Position"),
    "education": Text("Formation", "Education"),
    "skills": Text("Compétence", "Skill"),
    "certifications": Text("Certification", "Certification"),
    "projects": Text("Projet", "Project"),
    "languages": Text("Langue", "Language"),
    "volunteering": Text("Bénévolat", "Volunteering"),
}

FIELD_LABELS = {
    "first_name": LABELS["first_name"],
    "last_name": LABELS["last_name"],
    "headline": Text("Titre LinkedIn", "LinkedIn headline"),
    "location": Text("Lieu", "Location"),
    "email": LABELS["email"],
    "phones": Text("Téléphones", "Phones"),
    "websites": Text("Sites web", "Websites"),
    "summary": LABELS["summary"],
    "company": Text("Entreprise", "Company"),
    "title": Text("Intitulé", "Job title"),
    "start": LABELS["start"],
    "end": LABELS["end"],
    "description": LABELS["description"],
    "url": LABELS["url"],
    "notes": Text("Notes", "Notes"),
    "activities": Text("Activités", "Activities"),
    "proficiency": Text("Niveau", "Level"),
    "role": LABELS["role"],
    "cause": LABELS["cause"],
    "references_on_request": LABELS["references_on_request"],
}

EMPTY = Text("(vide)", "(empty)")


class UpdateError(Exception):
    """An expected problem, shown to the user as a plain message."""


# --- Reading the inputs ------------------------------------------------------


def read_snapshot(path: Path = SNAPSHOT_PATH) -> dict[str, Any]:
    """The profile data the profile files were written from."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise UpdateError(
            tr(
                f"Copie de l'archive introuvable ({path.as_posix()}). Ton profil a "
                "sans doute été créé avant cette fonctionnalité : la mise à jour ne "
                "peut pas savoir ce qui a changé depuis. Aucun fichier n'a été "
                "modifié. Pour repartir de ta nouvelle archive, sauvegarde tes "
                "corrections, puis relance /init-profil.",
                f"Copy of the archive not found ({path.as_posix()}). Your profile was "
                "probably created before this feature: the update cannot know what has "
                "changed since. No file was changed. To start again from your new "
                "archive, save your corrections, then run /init-profil again.",
            )
        ) from None
    except json.JSONDecodeError:
        data = None
    if not isinstance(data, dict):
        raise UpdateError(
            tr(
                f"La copie de l'archive est illisible : {path.as_posix()}. "
                "Aucun fichier n'a été modifié.",
                f"The copy of the archive is unreadable: {path.as_posix()}. "
                "No file was changed.",
            )
        )
    return data


def check_dates(previous: str | None, current: str | None) -> bool:
    """True when the new archive is newer than the previous one.

    An archive without a date in its name cannot be placed in time: it is
    compared anyway. An older archive stops the update.
    """
    if previous and current:
        if current < previous:
            raise UpdateError(
                tr(
                    f"Cette archive ({current}) est plus ancienne que celle de ton "
                    f"profil ({previous}). Dépose une archive plus récente.",
                    f"This archive ({current}) is older than the one of your profile "
                    f"({previous}). Drop a newer archive.",
                )
            )
        return current > previous
    return True


# --- Work file for the skill -------------------------------------------------


def changes_for_ai(
    changes: list[Change], previous: str | None, current: str | None
) -> dict[str, Any]:
    """What the AI writes before `--apply`, as read by the skill."""
    new = [change for change in changes if change.kind == NEW]
    return {
        "previous_archive_date": previous,
        "archive_date": current,
        "new_experiences": [c.label for c in new if c.section == "experiences"],
        "new_projects": [c.label for c in new if c.section == "projects"],
        "new_skills": [c.label for c in new if c.section == "skills"],
        "suggestions": [
            {"section": c.section, "id": c.label, "before": c.before, "after": c.after}
            for c in changes
            # A description removed on LinkedIn gives no suggestion: the
            # AI would have nothing to write from.
            if c.kind == CHANGED
            and (c.section, c.field) in SUGGESTION_FIELDS
            and c.after
        ],
    }


# --- Report ------------------------------------------------------------------


def shown(value: Any) -> str:
    """A value as the user reads it in the report."""
    if value is None or value == "" or value == []:
        return str(EMPTY)
    if isinstance(value, list):
        return ", ".join(
            shown(item.get("url") if isinstance(item, dict) else item) for item in value
        )
    if isinstance(value, bool):
        return yes_no(value)
    return str(value)


def plain(entry: dict[str, Any], field: str) -> Any:
    item = entry.get(field)
    return item.get("value") if isinstance(item, dict) else item


def period(entry: dict[str, Any]) -> str:
    start = plain(entry, "start")
    if not start:
        return ""
    return f" ({start} → {plain(entry, 'end') or PRESENT_TEXT})"


def describe_new(change: Change) -> str:
    """One line describing a new entry."""
    entry = change.entry
    name = ENTRY_NAMES[change.section]
    if change.section == "experiences":
        company, title = plain(entry, "company"), plain(entry, "title")
        return f"{name}{colon()}{company}, {title}{period(entry)}"
    if change.section == "projects":
        return f"{name}{colon()}{plain(entry, 'title')}{period(entry)}"
    if change.section == "certifications":
        date = plain(entry, "start")
        return f"{name}{colon()}{change.label}" + (f" ({date})" if date else "")
    if change.section == "languages":
        level = plain(entry, "proficiency")
        return f"{name}{colon()}{change.label}" + (f" ({level})" if level else "")
    return f"{name}{colon()}{change.label}"


def quoted(text: Any) -> list[str]:
    """A text as a Markdown quote, kept whole, line breaks included."""
    return [f"  > {line}" if line else "  >" for line in shown(text).splitlines()]


def suggestion_lines(texts: Any) -> list[str]:
    """The AI suggestions for a changed description, ready to copy."""
    texts = texts if isinstance(texts, dict) else {}
    lines = []
    bullets = texts.get("bullets")
    if isinstance(bullets, list) and bullets:
        lines.append(
            tr(
                "  Suggestions de points, à copier si elles te plaisent :",
                "  Suggested points, to copy if you like them:",
            )
        )
        for bullet in bullets:
            bullet = bullet if isinstance(bullet, dict) else {}
            lines.append(f"  - FR{colon()}{shown(bullet.get('fr'))}")
            lines.append(f"    EN{colon()}{shown(bullet.get('en'))}")
    for key, name in (("summary_fr", "FR"), ("summary_en", "EN")):
        if texts.get(key):
            title = tr(
                f"  Suggestion de résumé ({name}) :", f"  Suggested summary ({name}):"
            )
            lines += [title, *quoted(texts[key])]
    return lines or [tr("  Aucune suggestion rédigée.", "  No suggestion written.")]


def describe_changed(
    change: Change, applied: bool = False, suggestions: dict[str, Any] | None = None
) -> list[str]:
    """The lines of a changed value, with before and after."""
    label = FIELD_LABELS.get(change.field, change.field)
    prefix = (
        ""
        if change.section in ("identity", "summary", "references_on_request")
        else f"{change.label}, "
    )
    if (change.section, change.field) in SUGGESTION_FIELDS:
        return [
            (
                tr(
                    f"- {prefix}{label} modifiée sur LinkedIn. Tes textes ont été "
                    "écrits à partir de l'ancien texte : vérifie qu'ils sont "
                    "toujours justes.",
                    f"- {prefix}{label} changed on LinkedIn. Your texts were written from "
                    "the former text: check that they are still right.",
                )
            ),
            tr("  Avant :", "  Before:"),
            *quoted(change.before),
            tr("  Après :", "  After:"),
            *quoted(change.after),
            *(
                suggestion_lines((suggestions or {}).get(change.label))
                if applied
                else [
                    tr(
                        "  Suggestions : ajoutées par l'étape suivante (`--apply`).",
                        "  Suggestions: added by the next step (`--apply`).",
                    )
                ]
            ),
        ]
    if change.field == "summary":
        return [
            tr(f"- {label} modifié.", f"- {label} changed."),
            tr("  Avant :", "  Before:"),
            *quoted(change.before),
            tr("  Après :", "  After:"),
            *quoted(change.after),
        ]
    if change.section == "identity" and change.field in CONTACT_FIELDS:
        # The AI reads this report: the value stays in its own file (#103).
        place = ARCHIVE_CONTACT_PATH.as_posix()
        return [
            tr(
                f"- {label} : modifié sur LinkedIn. Nouvelle valeur dans {place}.",
                f"- {label}: changed on LinkedIn. New value in {place}.",
            )
        ]
    before, after = shown(change.before), shown(change.after)
    if change.field == "end" and change.section in ENTRY_NAMES:
        # An empty end date means a current position, project or role.
        before = str(PRESENT_TEXT) if change.before is None else before
        after = str(PRESENT_TEXT) if change.after is None else after
    return [f"- {prefix}{label}{colon()}{before} → {after}"]


def missing_advice(change: Change) -> str:
    name = ENTRY_NAMES[change.section]
    if change.section in ("experiences", "projects"):
        return tr(
            f"- {name} : {change.label}. Si tu ne veux plus l'afficher, "
            "mets « Visible : non ».",
            f"- {name}: {change.label}. If you no longer want to show it, write "
            '"Visible: no".',
        )
    return tr(
        f"- {name} : {change.label}. À retirer de ton profil si tu veux.",
        f"- {name}: {change.label}. To remove from your profile if you want.",
    )


def render_report(
    changes: list[Change],
    previous: str | None,
    current: str | None,
    applied: bool = False,
    suggestions: dict[str, Any] | None = None,
    not_added: dict[tuple[str, str], list[str]] | None = None,
    found_skills: list[str] | None = None,
    known_skills: list[str] | None = None,
) -> str:
    """The update report, in Markdown, grouped as the user acts on it.

    With `applied`, the report tells what `--apply` added and shows the AI
    suggestions. `not_added` holds the new entries `--apply` could not place,
    with their lines, for the user to copy. `found_skills` holds the skills
    found in the texts of the new entries and added by `--apply` (#75).
    `known_skills` holds the skills that the profile already had (#139).
    """
    not_added = not_added or {}
    known_skills = known_skills or []
    undated = tr("sans date", "no date")
    new_date, former_date = current or undated, previous or undated
    lines = [
        tr(
            f"# Mise à jour du profil : archive du {new_date} "
            f"(précédente : {former_date})",
            f"# Profile update: archive of {new_date} (previous: {former_date})",
        ),
        "",
    ]
    if not changes:
        return "\n".join(
            [
                *lines,
                tr(
                    "Rien n'a changé : ton profil est à jour.",
                    "Nothing has changed: your profile is up to date.",
                ),
                "",
            ]
        )

    added = [
        c
        for c in changes
        if c.kind == NEW
        and c.section in ADDED_SECTIONS
        and (c.section, c.label) not in not_added
        and not (c.section == "skills" and c.label in known_skills)
    ]
    to_report = [
        c
        for c in changes
        if c.kind == CHANGED or (c.kind == NEW and c.section not in ADDED_SECTIONS)
    ]
    missing = [c for c in changes if c.kind == MISSING]

    if added or found_skills:
        title = tr(
            "Sera ajouté automatiquement (étape `--apply`)",
            "Will be added automatically (`--apply` step)",
        )
        if applied:
            title = tr("Ajouté automatiquement", "Added automatically")
        lines += [f"## ✅ {title}", ""]
        skills = [c.label for c in added if c.section == "skills"]
        lines += [f"- {describe_new(c)}" for c in added if c.section != "skills"]
        if skills:
            lines.append(
                tr(
                    f"- Compétences : {', '.join(skills)} (mise en avant : non, "
                    "à changer si tu veux)",
                    f"- Skills: {', '.join(skills)} (featured: no, to change if you "
                    "want)",
                )
            )
        if found_skills:
            lines.append(
                tr(
                    "- Compétences trouvées dans les textes : "
                    f"{', '.join(found_skills)} "
                    "(absentes de tes compétences LinkedIn, mise en avant : non)",
                    f"- Skills found in the texts: {', '.join(found_skills)} "
                    "(not in your LinkedIn skills, featured: no)",
                )
            )
        lines.append("")

    if known_skills:
        lines += [
            tr(
                "## ℹ️ Déjà dans tes compétences (rien n'a été ajouté)",
                "## ℹ️ Already in your skills (nothing was added)",
            ),
            "",
            f"- {', '.join(known_skills)}",
            "",
        ]

    if to_report:
        lines += [
            tr(
                "## ✏️ À reporter toi-même si tu le souhaites",
                "## ✏️ To report yourself if you want",
            ),
            "",
        ]
        for section, title in SECTION_TITLES.items():
            group = [c for c in to_report if c.section == section]
            if not group:
                continue
            lines += [f"### {title}", ""]
            for change in group:
                if change.kind == NEW:
                    lines.append(
                        tr(
                            f"- Nouvelle entrée, à ajouter : {describe_new(change)}",
                            f"- New entry, to add: {describe_new(change)}",
                        )
                    )
                else:
                    lines += describe_changed(change, applied, suggestions)
            lines.append("")

    if not_added:
        lines += [
            tr(
                "## ⚠️ Pas pu être ajouté automatiquement",
                "## ⚠️ Could not be added automatically",
            ),
            "",
            (
                tr(
                    "Le titre de section ou l'entrée qui sert de repère a changé dans "
                    "ton fichier : rien n'a été inséré au hasard. Copie ces lignes à "
                    "la bonne place si tu veux les garder.",
                    "The section title or the entry used as a landmark has changed in your "
                    "file: nothing was inserted at random. Copy these lines to the right "
                    "place if you want to keep them.",
                )
            ),
            "",
        ]
        for (section, label), content in not_added.items():
            lines += [
                f"- {ENTRY_NAMES[section]}{colon()}{label}",
                "",
                "```markdown",
                *content,
                "```",
                "",
            ]

    if missing:
        lines += [
            tr(
                "## 🗑️ Absent de la nouvelle archive (rien n'a été supprimé)",
                "## 🗑️ Not in the new archive (nothing was deleted)",
            ),
            "",
        ]
        lines += [missing_advice(c) for c in missing]
        lines.append("")

    return "\n".join(lines)


# --- Applying the update -----------------------------------------------------


def read_work_json(path: Path, required: bool = True) -> dict[str, Any]:
    """A work file of the update. An optional missing file gives `{}`."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        if not required:
            return {}
        raise UpdateError(
            tr(
                f"Fichier introuvable : {path.as_posix()}. Lance d'abord "
                "`uv run update-profil`.",
                f"File not found: {path.as_posix()}. Run `uv run update-profil` first.",
            )
        ) from None
    except json.JSONDecodeError:
        data = None
    if not isinstance(data, dict):
        raise UpdateError(
            tr(
                f"Ce fichier n'est pas un objet JSON valide : {path.as_posix()}",
                f"This file is not a valid JSON object: {path.as_posix()}",
            )
        )
    return data


def skill_texts(name: str, ai: dict[str, Any]) -> dict[str, Any]:
    """The French and English names written by the AI for a new skill."""
    return next(
        (
            skill
            for skill in ai.get("skills") or []
            if isinstance(skill, dict) and skill.get("name") == name
        ),
        {},
    )


def skill_row(name: str, ai: dict[str, Any]) -> str:
    """A row of the skills table, with the names written by the AI.

    The French name defaults to the archive name. A new skill is never
    featured: the user decides.
    """
    texts = skill_texts(name, ai)
    cells = [
        cell(texts.get("name_fr") or name),
        cell(texts.get("name_en")),
        yes_no(False),
    ]
    return row(cells, src_linkedin("Skills.csv"))


def known_skills(profil: str) -> set[str]:
    """The names of the skills table, in both languages, ready to be compared."""
    return {
        same_name(name) for name in table_names(profil, LABELS["skills"].versions())
    }


def split_new_skills(
    profil: str, names: list[str], ai: dict[str, Any]
) -> tuple[list[str], list[str]]:
    """The new skills of LinkedIn to add, and the ones already in the table.

    The user may have written a skill by hand before LinkedIn had it, or in the
    other language: it is never added twice (issue #139).
    """
    known = known_skills(profil)
    new, already_there = [], []
    for name in names:
        texts = skill_texts(name, ai)
        forms = {
            same_name(form)
            for form in (name, texts.get("name_fr"), texts.get("name_en"))
            if form
        }
        (already_there if forms & known else new).append(name)
        known |= forms
    return new, already_there


def new_found_skills(
    profil: str, new_data: dict[str, Any], ai: dict[str, Any], ids: list[str]
) -> list[dict[str, Any]]:
    """The skills found in the texts of the new entries (issue #75).

    A skill already in the table of `profil.md`, under any of its names, is
    left out: found by an earlier run, or added by the user.
    """
    known = known_skills(profil)
    return [
        skill
        for skill in sort_found_skills(new_data, ai, ids).kept
        if not {
            same_name(name)
            for name in (skill["name"], skill["name_fr"], skill["name_en"])
            if name
        }
        & known
    ]


def found_skill_row(skill: dict[str, Any]) -> str:
    """A row of the skills table for a found skill, never featured."""
    cells = [cell(skill["name_fr"]), cell(skill["name_en"]), yes_no(False)]
    return row(cells, src_found(skill["found_in"]))


def certification_row(entry: dict[str, Any]) -> str:
    cells = [
        cell(entry["name"]["value"]),
        cell(entry["authority"]["value"]),
        cell(entry["start"]["value"]),
        cell(entry["url"]["value"], placeholder=NONE),
    ]
    return row(cells, src_of(entry["name"]))


SKILLS_COLUMNS = ["skill_fr", "skill_en", "featured"]
CERTIFICATIONS_COLUMNS = ["certification", "authority", "certification_date", "url"]


@dataclass
class Applied:
    """The new texts of the three files, and what could not be placed."""

    texts: dict[Path, str]
    not_added: dict[tuple[str, str], list[str]]
    touched: list[Path] = field(default_factory=list)
    # Skills found in the texts of the new entries and added (issue #75).
    found_skills: list[str] = field(default_factory=list)
    # New on LinkedIn, but already in the skills table (issue #139).
    known_skills: list[str] = field(default_factory=list)


def says_nothing(line: str) -> bool:
    """`Aucune expérience dans l'archive.`, in French or in English."""
    empty = LABEL_FORMS["no_experience"] | LABEL_FORMS["no_project"]
    return normalized(line) in empty


def add_entries(
    text: str,
    new: list[Change],
    order: list[str],
    block_of: Any,
) -> tuple[str, bool]:
    """Insert the new entries of `experiences.md` or `projets.md`.

    An entry always finds a place: before the next known entry, or at the
    end of the file.
    """
    changed = False
    for change in new:
        if heading_index(split_lines(text), change.label) >= 0:
            continue  # Already added by the user: never twice.
        text = insert_entry(
            text, change.label, block_of(change.entry), order, says_nothing
        )
        changed = True
    return text, changed


def add_rows(
    text: str,
    section: str,
    labels: list[str],
    rows: list[str],
    table_header: list[str],
    not_added: dict[tuple[str, str], list[str]],
) -> tuple[str, bool]:
    """Add the rows of new skills or certifications to `profil.md`."""
    if not rows:
        return text, False
    result = append_rows(text, LABELS[section].versions(), table_header, rows, is_none)
    if result is None:
        for name, line in zip(labels, rows, strict=True):
            not_added[(section, name)] = [line]
        return text, False
    return result, True


def apply_changes(
    files: dict[Path, str],
    changes: list[Change],
    new_data: dict[str, Any],
    ai: dict[str, Any],
) -> Applied:
    """The three files with the new entries added. Nothing is written here."""
    not_added: dict[tuple[str, str], list[str]] = {}

    def new_in(section: str) -> list[Change]:
        return [c for c in changes if c.kind == NEW and c.section == section]

    experiences, experiences_changed = add_entries(
        files[EXPERIENCES_PATH],
        new_in("experiences"),
        [item["id"] for item in new_data["experiences"]],
        lambda entry: experience_entry(entry, ai),
    )
    # Found skills only count in the new entries: the others are already in
    # the profile, with the skills of their time (issue #75).
    new_ids = [
        c.label
        for c in changes
        if c.kind == NEW and c.section in ("experiences", "projects")
    ]
    allowed = allowed_skills(new_data, ai, new_ids)
    projects, projects_changed = add_entries(
        files[PROJECTS_PATH],
        new_in("projects"),
        [item["id"] for item in new_data["projects"]],
        lambda entry: project_entry(entry, ai, allowed),
    )
    skills, already_there = split_new_skills(
        files[PROFIL_PATH], [c.label for c in new_in("skills")], ai
    )
    profil, skills_changed = add_rows(
        files[PROFIL_PATH],
        "skills",
        skills,
        [skill_row(name, ai) for name in skills],
        header(SKILLS_COLUMNS),
        not_added,
    )
    found = new_found_skills(profil, new_data, ai, new_ids)
    profil, found_changed = add_rows(
        profil,
        "skills",
        [skill["name_fr"] for skill in found],
        [found_skill_row(skill) for skill in found],
        header(SKILLS_COLUMNS),
        not_added,
    )
    certifications = new_in("certifications")
    profil, certifications_changed = add_rows(
        profil,
        "certifications",
        [c.label for c in certifications],
        [certification_row(c.entry) for c in certifications],
        header(CERTIFICATIONS_COLUMNS),
        not_added,
    )

    date = new_data.get("archive_date")
    touched = {
        PROFIL_PATH: skills_changed or found_changed or certifications_changed,
        EXPERIENCES_PATH: experiences_changed,
        PROJECTS_PATH: projects_changed,
    }
    texts = {
        PROFIL_PATH: profil,
        EXPERIENCES_PATH: experiences,
        PROJECTS_PATH: projects,
    }
    return Applied(
        texts={
            path: set_front_matter(text, date, touched[path])
            for path, text in texts.items()
        },
        not_added=not_added,
        touched=[path for path, changed in touched.items() if changed],
        found_skills=[skill["name_fr"] for skill in found] if found_changed else [],
        known_skills=already_there,
    )


def apply_update() -> tuple[list[Change], Applied]:
    """Add the new entries, replace the snapshot and complete the report.

    The work files must come from the same `update-profil` run as the
    snapshot: otherwise nothing is written. The three files are built before
    any is written, so an error leaves no half-updated profile.
    """
    plan = read_work_json(UPDATE_CHANGES_PATH)
    new_data = restore_contact(
        read_work_json(PROFILE_DATA_PATH), read_work_json(ARCHIVE_CONTACT_PATH)
    )
    ai = read_work_json(AI_TEXTS_PATH, required=False)
    snapshot = read_snapshot()
    previous, current = plan.get("previous_archive_date"), plan.get("archive_date")
    if (
        new_data.get("archive_date") != current
        or snapshot.get("archive_date") != previous
    ):
        raise UpdateError(
            tr(
                "Les fichiers de travail ne correspondent pas à ton profil. "
                "Relance `uv run update-profil`, puis la rédaction des textes. "
                "Aucun fichier n'a été modifié.",
                "The work files do not match your profile. Run `uv run update-profil` "
                "again, then write the texts again. No file was changed.",
            )
        )
    missing = [
        path.as_posix()
        for path in (PROFIL_PATH, EXPERIENCES_PATH, PROJECTS_PATH)
        if not path.exists()
    ]
    if missing:
        raise UpdateError(
            tr(
                f"Fichier(s) du profil introuvable(s) : {', '.join(missing)}. "
                "Aucun fichier n'a été modifié.",
                f"Profile file(s) not found: {', '.join(missing)}. No file was changed.",
            )
        )

    changes = compare_profiles(snapshot, new_data)
    files = {
        # Some editors on Windows add an invisible mark (BOM) at the start.
        path: path.read_text(encoding="utf-8-sig")
        for path in (PROFIL_PATH, EXPERIENCES_PATH, PROJECTS_PATH)
    }
    applied = apply_changes(files, changes, new_data, ai)
    for path, text in applied.texts.items():
        if text != files[path]:
            path.write_text(text, encoding="utf-8")
    save_snapshot(new_data)
    suggestions = (
        ai.get("suggestions") if isinstance(ai.get("suggestions"), dict) else {}
    )
    UPDATE_REPORT_PATH.write_text(
        render_report(
            changes,
            previous,
            current,
            True,
            suggestions,
            applied.not_added,
            applied.found_skills,
            applied.known_skills,
        ),
        encoding="utf-8",
    )
    return changes, applied


# --- Command -----------------------------------------------------------------


@dataclass
class UpdateResult:
    """What `run` found. `up_to_date` means the archive is not newer."""

    previous: str | None
    current: str | None
    changes: list[Change] = field(default_factory=list)
    up_to_date: bool = False


def run(zip_path: Path) -> UpdateResult:
    """Compare the archive with the snapshot and write the three work files.

    Nothing is written when the archive is not newer than the snapshot.
    """
    snapshot = read_snapshot()
    previous = snapshot.get("archive_date")
    current = archive_date_from_name(zip_path)
    if not check_dates(previous, current):
        return UpdateResult(previous, current, up_to_date=True)

    new_data = build_profile_data(read_archive(zip_path), current)
    changes = compare_profiles(snapshot, new_data)
    save_profile_data(new_data, PROFILE_DATA_PATH)
    write_json(changes_for_ai(changes, previous, current), UPDATE_CHANGES_PATH)
    UPDATE_REPORT_PATH.write_text(
        render_report(changes, previous, current), encoding="utf-8"
    )
    return UpdateResult(previous, current, changes)


def main(argv: list[str] | None = None) -> int:
    """Run the command and return its exit code (0 on success, 1 on error)."""
    use_utf8_output()
    use_interface_language()
    parser = argparse.ArgumentParser(
        prog="update-profil",
        description=tr(
            "Compare une nouvelle archive LinkedIn avec celle de ton "
            "profil et prépare la mise à jour.",
            "Compares a new LinkedIn archive with the one of your profile and "
            "prepares the update.",
        ),
    )
    parser.add_argument(
        "archive",
        nargs="?",
        type=Path,
        help=tr(
            f"chemin du .zip (par défaut : le plus récent de {ARCHIVE_FOLDER}/)",
            f"path of the .zip (default: the most recent of {ARCHIVE_FOLDER}/)",
        ),
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help=tr(
            "ajoute les nouvelles entrées à ton profil, une fois les textes "
            "IA rédigés et vérifiés",
            "adds the new entries to your profile, once the AI texts are written and "
            "checked",
        ),
    )
    args = parser.parse_args(argv)

    if args.apply:
        return main_apply()

    try:
        zip_path = args.archive or find_latest_archive(ARCHIVE_FOLDER)
        check_archive(zip_path)
        result = run(zip_path)
    except (InitError, UpdateError) as error:
        print(error, file=sys.stderr)
        return 1

    print(tr(f"Archive : {zip_path}", f"Archive: {zip_path}"))
    if result.up_to_date:
        print(
            tr(
                f"Ton profil est déjà à jour avec cette archive ({result.current}). "
                "Aucun fichier n'a été modifié.",
                "Your profile is already up to date with this archive "
                f"({result.current}). No file was changed.",
            )
        )
        return 0
    if not result.changes:
        print(
            tr(
                "Rien n'a changé depuis ta dernière archive : ton profil est à jour. "
                "Aucun fichier du profil n'a été modifié.",
                "Nothing has changed since your last archive: your profile is up to "
                "date. No profile file was changed.",
            )
        )
        return 0

    counts = {
        kind: sum(change.kind == kind for change in result.changes)
        for kind in (NEW, CHANGED, MISSING)
    }
    print(
        tr(
            f"{counts[NEW]} nouveauté(s), {counts[CHANGED]} modification(s), "
            f"{counts[MISSING]} absence(s). Rapport : {UPDATE_REPORT_PATH.as_posix()}",
            f"{counts[NEW]} new, {counts[CHANGED]} changed, {counts[MISSING]} missing. "
            f"Report: {UPDATE_REPORT_PATH.as_posix()}",
        )
    )
    path = UPDATE_CHANGES_PATH.as_posix()
    print(tr(f"Textes à rédiger : {path}", f"Texts to write: {path}"))
    return 0


def main_apply() -> int:
    """Run `update-profil --apply` and print what was added."""
    try:
        changes, applied = apply_update()
    except UpdateError as error:
        print(error, file=sys.stderr)
        return 1
    added = sum(
        c.kind == NEW
        and c.section in ADDED_SECTIONS
        and (c.section, c.label) not in applied.not_added
        and not (c.section == "skills" and c.label in applied.known_skills)
        for c in changes
    )
    print(
        tr(
            f"{added} entrée(s) ajoutée(s) à ton profil. Aucune ligne existante n'a "
            "changé.",
            f"{added} entry(ies) added to your profile. No existing line has changed.",
        )
    )
    if applied.found_skills:
        print(
            tr(
                "Compétence(s) trouvée(s) dans les textes et ajoutée(s) : ",
                "Skill(s) found in the texts and added: ",
            )
            + ", ".join(applied.found_skills)
        )
    if applied.not_added:
        print(
            tr(
                f"{len(applied.not_added)} entrée(s) à placer toi-même : voir le "
                "rapport.",
                f"{len(applied.not_added)} entry(ies) to place yourself: see the "
                "report.",
            )
        )
    unreviewed = [path.as_posix() for path in applied.touched]
    path = UPDATE_REPORT_PATH.as_posix()
    print(tr(f"Rapport : {path}", f"Report: {path}"))
    if unreviewed:
        print(
            tr(
                "Relis les nouvelles entrées, puis passe reviewed à true : ",
                "Check the new entries, then change reviewed to true: ",
            )
            + ", ".join(unreviewed)
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
