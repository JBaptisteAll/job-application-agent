"""Write `profil.md`, `experiences.md` and `projets.md`: `uv run write-profile`.

This is the last step of the `/init-profil` skill (issue #26). It reads the
three work files and writes the three profile files in one go. The texts of
each file are built by `profile_writer` and `entries_writer`, without AI.

An existing profile file is never replaced without `--force`, so that the
user's corrections are not lost. If one file exists, none is written: the
three files always come from the same run.

Once the three files are written, the profile data they come from is saved to
`user_data/archive_snapshot.json`. A later `update-profil` compares a newer
archive with this copy, to find what changed since (issue #24).
"""

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from job_application_agent.console import use_utf8_output
from job_application_agent.contact import restore_contact
from job_application_agent.entries_writer import (
    ABOUT_EXPERIENCES,
    ABOUT_PROJECTS,
    render_experiences,
    render_projects,
)
from job_application_agent.language import (
    Text,
    as_language,
    set_language,
    tr,
    use_interface_language,
)
from job_application_agent.markers import (
    MISSING_FIGURE,
    TO_COMPLETE,
    count_placeholder,
)
from job_application_agent.paths import (
    AI_TEXTS_PATH,
    ANSWERS_PATH,
    ARCHIVE_CONTACT_PATH,
    EXPERIENCES_PATH,
    PROFIL_PATH,
    PROFILE_DATA_PATH,
    PROJECTS_PATH,
    SNAPSHOT_PATH,
)
from job_application_agent.profile_writer import ABOUT, render_profil

# Each output file, with the function that builds it and its "About" text.
OUTPUTS = {
    PROFIL_PATH: (render_profil, ABOUT),
    EXPERIENCES_PATH: (render_experiences, ABOUT_EXPERIENCES),
    PROJECTS_PATH: (render_projects, ABOUT_PROJECTS),
}


class WriteError(Exception):
    """An expected problem, shown to the user as a plain message."""


def read_json(path: Path, required: bool = True) -> dict[str, Any]:
    """Read a work file. An optional missing file gives an empty dictionary."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        if not required:
            return {}
        raise WriteError(
            tr(
                f"Fichier introuvable : {path.as_posix()}",
                f"File not found: {path.as_posix()}",
            )
        ) from None
    except json.JSONDecodeError:
        data = None
    if not isinstance(data, dict):
        raise WriteError(
            tr(
                f"Ce fichier n'est pas un objet JSON valide : {path.as_posix()}",
                f"This file is not a valid JSON object: {path.as_posix()}",
            )
        )
    return data


def count_in_body(text: str, about: Text, placeholder: str) -> int:
    """Count a placeholder, leaving out the "About" text that mentions it."""
    in_about = count_placeholder(str(about), placeholder)
    return count_placeholder(text, placeholder) - in_about


def save_snapshot(profile: dict[str, Any], path: Path = SNAPSHOT_PATH) -> None:
    """Keep the profile data the files were written from, for `update-profil`."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(profile, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def main(argv: list[str] | None = None) -> int:
    """Run the command and return its exit code (0 on success, 1 on error)."""
    use_utf8_output()
    use_interface_language()
    parser = argparse.ArgumentParser(
        prog="write-profile",
        description=tr(
            "Écrit profil.md, experiences.md et projets.md à partir des fichiers "
            "de travail.",
            "Writes profil.md, experiences.md and projets.md from the work files.",
        ),
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help=tr(
            "remplace les fichiers existants (tes corrections seraient perdues)",
            "replaces the existing files (your corrections would be lost)",
        ),
    )
    args = parser.parse_args(argv)

    existing = [path.as_posix() for path in OUTPUTS if path.exists()]
    if existing and not args.force:
        listed = ", ".join(existing)
        print(
            tr(
                f"Déjà présent(s) : {listed}. Aucun fichier n'est remplacé, pour "
                "ne pas perdre tes corrections.",
                f"Already there: {listed}. No file is replaced, so that your "
                "corrections are not lost.",
            ),
            file=sys.stderr,
        )
        return 1

    try:
        profile = restore_contact(
            read_json(PROFILE_DATA_PATH), read_json(ARCHIVE_CONTACT_PATH)
        )
        answers = read_json(ANSWERS_PATH)
        ai = read_json(AI_TEXTS_PATH, required=False)
    except WriteError as error:
        print(error, file=sys.stderr)
        return 1

    # The labels follow the language saved with the answers.
    set_language(as_language(answers.get("interface_language")))
    generated_on = datetime.now().astimezone().date().isoformat()
    texts = {
        path: render(profile, answers, ai, generated_on)
        for path, (render, _) in OUTPUTS.items()
    }
    # Every file is built before any is written, so that an error leaves no
    # half-written profile.
    for path, text in texts.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    save_snapshot(profile)

    if not ai:
        print(
            tr(
                f"Aucun texte IA trouvé ({AI_TEXTS_PATH.as_posix()}) : les textes "
                f"IA sont marqués {TO_COMPLETE}.",
                f"No AI text found ({AI_TEXTS_PATH.as_posix()}): the AI texts are "
                f"marked {TO_COMPLETE}.",
            )
        )
    for path, (_, about) in OUTPUTS.items():
        to_complete = count_in_body(texts[path], about, TO_COMPLETE)
        figures = count_in_body(texts[path], about, MISSING_FIGURE)
        print(
            tr(f"{path.as_posix()} écrit : ", f"{path.as_posix()} written: ")
            + f"{to_complete} {TO_COMPLETE}, {figures} {MISSING_FIGURE}."
        )
    print(
        tr(
            "Relis les trois fichiers, puis passe reviewed à true dans chacun.",
            "Check the three files, then change reviewed to true in each one.",
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
