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
are written and checked. No AI is called here.

Messages are in French for now. English texts are tracked in #55.
"""

import argparse
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from job_application_agent.archive import read_archive
from job_application_agent.console import use_utf8_output
from job_application_agent.init_profile import (
    InitError,
    check_archive,
    find_latest_archive,
    write_json,
)
from job_application_agent.paths import (
    ARCHIVE_FOLDER,
    PROFILE_DATA_PATH,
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
from job_application_agent.profile_writer import LABELS_FR

# New entries of these sections are added to the profile files by `--apply`.
# New entries of the other sections are listed, for the user to add.
ADDED_SECTIONS = ["experiences", "projects", "certifications", "skills"]

# Fields whose change leaves the AI texts of an entry out of date: the AI
# writes suggestions from the new text, shown in the report.
SUGGESTION_FIELDS = {("experiences", "description"), ("projects", "description")}

SECTION_TITLES = {
    "identity": LABELS_FR["identity"],
    "summary": LABELS_FR["positioning"],
    "experiences": LABELS_FR["experiences"],
    "education": LABELS_FR["education"],
    "skills": LABELS_FR["skills"],
    "certifications": LABELS_FR["certifications"],
    "projects": LABELS_FR["projects"],
    "languages": LABELS_FR["languages"],
    "volunteering": LABELS_FR["volunteering"],
    "references_on_request": LABELS_FR["references"],
}

ENTRY_NAMES = {
    "experiences": "Expérience",
    "education": "Formation",
    "skills": "Compétence",
    "certifications": "Certification",
    "projects": "Projet",
    "languages": "Langue",
    "volunteering": "Bénévolat",
}

FIELD_LABELS = {
    "first_name": LABELS_FR["first_name"],
    "last_name": LABELS_FR["last_name"],
    "headline": "Titre LinkedIn",
    "location": "Lieu",
    "email": LABELS_FR["email"],
    "phones": "Téléphones",
    "websites": "Sites web",
    "summary": LABELS_FR["summary"],
    "company": "Entreprise",
    "title": "Intitulé",
    "start": LABELS_FR["start"],
    "end": LABELS_FR["end"],
    "description": LABELS_FR["description"],
    "url": LABELS_FR["url"],
    "notes": "Notes",
    "activities": "Activités",
    "proficiency": "Niveau",
    "role": LABELS_FR["role"],
    "cause": LABELS_FR["cause"],
    "references_on_request": LABELS_FR["references_on_request"],
}

EMPTY = "(vide)"
PRESENT = "présent"


class UpdateError(Exception):
    """An expected problem, shown to the user as a plain message."""


# --- Reading the inputs ------------------------------------------------------


def read_snapshot(path: Path = SNAPSHOT_PATH) -> dict[str, Any]:
    """The profile data the profile files were written from."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise UpdateError(
            f"Copie de l'archive introuvable ({path.as_posix()}). Ton profil a "
            "sans doute été créé avant cette fonctionnalité : la mise à jour ne "
            "peut pas savoir ce qui a changé depuis. Aucun fichier n'a été "
            "modifié. Pour repartir de ta nouvelle archive, sauvegarde tes "
            "corrections, puis relance /init-profil."
        ) from None
    except json.JSONDecodeError:
        data = None
    if not isinstance(data, dict):
        raise UpdateError(
            f"La copie de l'archive est illisible : {path.as_posix()}. "
            "Aucun fichier n'a été modifié."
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
                f"Cette archive ({current}) est plus ancienne que celle de ton "
                f"profil ({previous}). Dépose une archive plus récente."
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
            if c.kind == CHANGED and (c.section, c.field) in SUGGESTION_FIELDS
        ],
    }


# --- Report ------------------------------------------------------------------


def shown(value: Any) -> str:
    """A value as the user reads it in the report."""
    if value is None or value == "" or value == []:
        return EMPTY
    if isinstance(value, list):
        return ", ".join(
            shown(item.get("url") if isinstance(item, dict) else item) for item in value
        )
    if value is True:
        return LABELS_FR["yes"]
    if value is False:
        return LABELS_FR["no"]
    return str(value)


def plain(entry: dict[str, Any], field: str) -> Any:
    item = entry.get(field)
    return item.get("value") if isinstance(item, dict) else item


def period(entry: dict[str, Any]) -> str:
    start = plain(entry, "start")
    if not start:
        return ""
    return f" ({start} → {plain(entry, 'end') or PRESENT})"


def describe_new(change: Change) -> str:
    """One line describing a new entry."""
    entry = change.entry
    name = ENTRY_NAMES[change.section]
    if change.section == "experiences":
        company, title = plain(entry, "company"), plain(entry, "title")
        return f"{name} : {company}, {title}{period(entry)}"
    if change.section == "projects":
        return f"{name} : {plain(entry, 'title')}{period(entry)}"
    if change.section == "certifications":
        date = plain(entry, "start")
        return f"{name} : {change.label}" + (f" ({date})" if date else "")
    if change.section == "languages":
        level = plain(entry, "proficiency")
        return f"{name} : {change.label}" + (f" ({level})" if level else "")
    return f"{name} : {change.label}"


def quoted(text: Any) -> list[str]:
    """A text as a Markdown quote, kept whole, line breaks included."""
    return [f"  > {line}" if line else "  >" for line in shown(text).splitlines()]


def describe_changed(change: Change) -> list[str]:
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
                f"- {prefix}{label} modifiée sur LinkedIn. Tes textes ont été "
                "écrits à partir de l'ancien texte : vérifie qu'ils sont "
                "toujours justes."
            ),
            "  Avant :",
            *quoted(change.before),
            "  Après :",
            *quoted(change.after),
            "  Suggestions : ajoutées par l'étape suivante (`--apply`).",
        ]
    if change.field == "summary":
        return [
            f"- {label} modifié.",
            "  Avant :",
            *quoted(change.before),
            "  Après :",
            *quoted(change.after),
        ]
    before, after = shown(change.before), shown(change.after)
    if change.field == "end" and change.section in ENTRY_NAMES:
        # An empty end date means a current position, project or role.
        before = PRESENT if change.before is None else before
        after = PRESENT if change.after is None else after
    return [f"- {prefix}{label} : {before} → {after}"]


def missing_advice(change: Change) -> str:
    name = ENTRY_NAMES[change.section]
    if change.section in ("experiences", "projects"):
        return (
            f"- {name} : {change.label}. Si tu ne veux plus l'afficher, "
            "mets « Afficher : non »."
        )
    return f"- {name} : {change.label}. À retirer de ton profil si tu veux."


def render_report(
    changes: list[Change],
    previous: str | None,
    current: str | None,
    applied: bool = False,
) -> str:
    """The update report, in Markdown, grouped as the user acts on it."""
    lines = [
        (
            f"# Mise à jour du profil : archive du {current or 'sans date'} "
            f"(précédente : {previous or 'sans date'})"
        ),
        "",
    ]
    if not changes:
        return "\n".join([*lines, "Rien n'a changé : ton profil est à jour.", ""])

    added = [c for c in changes if c.kind == NEW and c.section in ADDED_SECTIONS]
    to_report = [
        c
        for c in changes
        if c.kind == CHANGED or (c.kind == NEW and c.section not in ADDED_SECTIONS)
    ]
    missing = [c for c in changes if c.kind == MISSING]

    if added:
        title = (
            "Ajouté automatiquement"
            if applied
            else ("Sera ajouté automatiquement (étape `--apply`)")
        )
        lines += [f"## ✅ {title}", ""]
        skills = [c.label for c in added if c.section == "skills"]
        lines += [f"- {describe_new(c)}" for c in added if c.section != "skills"]
        if skills:
            lines.append(
                f"- Compétences : {', '.join(skills)} (mise en avant : non, "
                "à changer si tu veux)"
            )
        lines.append("")

    if to_report:
        lines += ["## ✏️ À reporter toi-même si tu le souhaites", ""]
        for section, title in SECTION_TITLES.items():
            group = [c for c in to_report if c.section == section]
            if not group:
                continue
            lines += [f"### {title}", ""]
            for change in group:
                if change.kind == NEW:
                    lines.append(
                        f"- Nouvelle entrée, à ajouter : {describe_new(change)}"
                    )
                else:
                    lines += describe_changed(change)
            lines.append("")

    if missing:
        lines += ["## 🗑️ Absent de la nouvelle archive (rien n'a été supprimé)", ""]
        lines += [missing_advice(c) for c in missing]
        lines.append("")

    return "\n".join(lines)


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
    write_json(new_data, PROFILE_DATA_PATH)
    write_json(changes_for_ai(changes, previous, current), UPDATE_CHANGES_PATH)
    UPDATE_REPORT_PATH.write_text(
        render_report(changes, previous, current), encoding="utf-8"
    )
    return UpdateResult(previous, current, changes)


def main(argv: list[str] | None = None) -> int:
    """Run the command and return its exit code (0 on success, 1 on error)."""
    use_utf8_output()
    parser = argparse.ArgumentParser(
        prog="update-profil",
        description="Compare une nouvelle archive LinkedIn avec celle de ton "
        "profil et prépare la mise à jour.",
    )
    parser.add_argument(
        "archive",
        nargs="?",
        type=Path,
        help=f"chemin du .zip (par défaut : le plus récent de {ARCHIVE_FOLDER}/)",
    )
    args = parser.parse_args(argv)

    try:
        zip_path = args.archive or find_latest_archive(ARCHIVE_FOLDER)
        check_archive(zip_path)
        result = run(zip_path)
    except (InitError, UpdateError) as error:
        print(error, file=sys.stderr)
        return 1

    print(f"Archive : {zip_path}")
    if result.up_to_date:
        print(
            f"Ton profil est déjà à jour avec cette archive ({result.current}). "
            "Aucun fichier n'a été modifié."
        )
        return 0
    if not result.changes:
        print(
            "Rien n'a changé depuis ta dernière archive : ton profil est à jour. "
            "Aucun fichier du profil n'a été modifié."
        )
        return 0

    counts = {
        kind: sum(change.kind == kind for change in result.changes)
        for kind in (NEW, CHANGED, MISSING)
    }
    print(
        f"{counts[NEW]} nouveauté(s), {counts[CHANGED]} modification(s), "
        f"{counts[MISSING]} absence(s). Rapport : {UPDATE_REPORT_PATH.as_posix()}"
    )
    print(f"Textes à rédiger : {UPDATE_CHANGES_PATH.as_posix()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
