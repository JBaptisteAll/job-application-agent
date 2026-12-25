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
    ABOUT_EXPERIENCES_FR,
    ABOUT_PROJECTS_FR,
    render_experiences,
    render_projects,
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
from job_application_agent.profile_writer import ABOUT_FR, TO_COMPLETE, render_profil

MISSING_FIGURE = "[CHIFFRE ?]"

# Each output file, with the function that builds it and its "About" text.
OUTPUTS = {
    PROFIL_PATH: (render_profil, ABOUT_FR),
    EXPERIENCES_PATH: (render_experiences, ABOUT_EXPERIENCES_FR),
    PROJECTS_PATH: (render_projects, ABOUT_PROJECTS_FR),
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
        raise WriteError(f"Fichier introuvable : {path.as_posix()}") from None
    except json.JSONDecodeError:
        data = None
    if not isinstance(data, dict):
        raise WriteError(
            f"Ce fichier n'est pas un objet JSON valide : {path.as_posix()}"
        )
    return data


def count_in_body(text: str, about: str, placeholder: str) -> int:
    """Count a placeholder, leaving out the "About" text that mentions it."""
    return text.count(placeholder) - about.count(placeholder)


def save_snapshot(profile: dict[str, Any], path: Path = SNAPSHOT_PATH) -> None:
    """Keep the profile data the files were written from, for `update-profil`."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(profile, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def main(argv: list[str] | None = None) -> int:
    """Run the command and return its exit code (0 on success, 1 on error)."""
    use_utf8_output()
    parser = argparse.ArgumentParser(
        prog="write-profile",
        description="Écrit profil.md, experiences.md et projets.md "
        "à partir des fichiers de travail.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="remplace les fichiers existants (tes corrections seraient perdues)",
    )
    args = parser.parse_args(argv)

    existing = [path.as_posix() for path in OUTPUTS if path.exists()]
    if existing and not args.force:
        print(
            f"Déjà présent(s) : {', '.join(existing)}. Aucun fichier n'est "
            "remplacé, pour ne pas perdre tes corrections.",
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
            f"Aucun texte IA trouvé ({AI_TEXTS_PATH.as_posix()}) : "
            "les textes IA sont marqués [À COMPLÉTER]."
        )
    for path, (_, about) in OUTPUTS.items():
        to_complete = count_in_body(texts[path], about, TO_COMPLETE)
        figures = count_in_body(texts[path], about, MISSING_FIGURE)
        print(
            f"{path.as_posix()} écrit : {to_complete} [À COMPLÉTER], "
            f"{figures} [CHIFFRE ?]."
        )
    print("Relis les trois fichiers, puis passe reviewed à true dans chacun.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
