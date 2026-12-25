"""Entry point of the profile setup: `uv run init-profil [archive.zip]`.

This is the first step of the `/init-profil` Claude Code skill (issue #23).
It finds the LinkedIn export, reads it with `read_archive`, builds the
profile structure with `build_profile_data`, and saves it as JSON in
`user_data/work/profile_data.json` for the next steps. It also writes the exact text
of every onboarding question in `user_data/work/questions.json` (issue #73), so the
skill shows them as they are. No AI is called here.

Messages are in French for now. English texts are tracked in #55.
"""

import argparse
import json
import sys
import zipfile
from pathlib import Path
from typing import Any

from job_application_agent.archive import ALLOWED_FILES, find_member, read_archive
from job_application_agent.console import use_utf8_output
from job_application_agent.contact import split_contact
from job_application_agent.onboarding_questions import build_questions
from job_application_agent.paths import (
    ARCHIVE_CONTACT_PATH,
    ARCHIVE_FOLDER,
    PROFILE_DATA_PATH,
    QUESTIONS_PATH,
)
from job_application_agent.profile_data import (
    archive_date_from_name,
    build_profile_data,
)

OUTPUT_PATH = PROFILE_DATA_PATH


class InitError(Exception):
    """An expected problem, shown to the user as a plain message."""


def find_latest_archive(folder: Path) -> Path:
    """Return the most recent `.zip` of `folder` and its subfolders.

    The date comes from the file name. A file without a date in its name
    counts as the oldest.
    """
    archives = list(folder.rglob("*.zip")) if folder.is_dir() else []
    if not archives:
        raise InitError(
            f"Aucune archive trouvée dans {folder.as_posix()}/. Dépose ton "
            "export LinkedIn (.zip) dans ce dossier, ou indique son chemin."
        )
    return max(
        archives, key=lambda path: (archive_date_from_name(path) or "", path.name)
    )


def check_archive(zip_path: Path) -> None:
    """Stop with a clear message if `zip_path` is not a LinkedIn export.

    The export is accepted as soon as one allowed file is found, because
    every file is optional (see `docs/archive-files.md`).
    """
    if not zip_path.is_file():
        raise InitError(f"Fichier introuvable : {zip_path}")
    try:
        with zipfile.ZipFile(zip_path) as archive:
            names = archive.namelist()
    except zipfile.BadZipFile:
        raise InitError(
            f"Ce fichier n'est pas une archive .zip valide : {zip_path}"
        ) from None
    if not any(find_member(names, name) for name in ALLOWED_FILES):
        raise InitError(f"Ce .zip ne ressemble pas à un export LinkedIn : {zip_path}")


def write_json(data: dict[str, Any], path: Path) -> None:
    """Save `data` as readable UTF-8 JSON, creating the folder if needed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def save_profile_data(data: dict[str, Any], output_path: Path) -> None:
    """Save the profile structure, with the phone and the email apart (#103)."""
    without_contact, contact = split_contact(data)
    write_json(contact, ARCHIVE_CONTACT_PATH)
    write_json(without_contact, output_path)


def write_profile_data(zip_path: Path, output_path: Path) -> dict[str, Any]:
    """Read the archive and save the profile structure as JSON."""
    data = build_profile_data(read_archive(zip_path), archive_date_from_name(zip_path))
    save_profile_data(data, output_path)
    return data


def summary(data: dict[str, Any], output_path: Path) -> str:
    """Return the one-line summary shown at the end of the run."""
    counts = [
        (len(data["experiences"]), "expérience(s)"),
        (len(data["education"]), "formation(s)"),
        (len(data["skills"]), "compétence(s)"),
        (len(data["certifications"]), "certification(s)"),
        (len(data["projects"]), "projet(s)"),
        (len(data["languages"]), "langue(s)"),
    ]
    details = ", ".join(f"{count} {label}" for count, label in counts)
    return f"Profil lu : {details}. Écrit dans {output_path.as_posix()}"


def main(argv: list[str] | None = None) -> int:
    """Run the command and return its exit code (0 on success, 1 on error)."""
    use_utf8_output()
    parser = argparse.ArgumentParser(
        prog="init-profil",
        description="Lit l'export LinkedIn et prépare la structure du profil.",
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
        data = write_profile_data(zip_path, OUTPUT_PATH)
        write_json(build_questions(data), QUESTIONS_PATH)
    except InitError as error:
        print(error, file=sys.stderr)
        return 1

    print(f"Archive : {zip_path}")
    print(summary(data, OUTPUT_PATH))
    print(f"Questions prêtes dans {QUESTIONS_PATH.as_posix()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
