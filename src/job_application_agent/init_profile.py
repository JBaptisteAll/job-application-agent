"""Entry point of the profile setup: `uv run init-profil [archive.zip]`.

This is the first step of the `/init-profil` Claude Code skill (issue #23).
It finds the LinkedIn export, reads it with `read_archive`, builds the
profile structure with `build_profile_data`, and saves it as JSON in
`user_data/work/profile_data.json` for the next steps. It also writes the exact text
of every onboarding question in `user_data/work/questions.json` (issue #73), so the
skill shows them as they are. No AI is called here.

`--language fr` or `--language en` is the answer to question 0 (issue #55): the
interface language, asked before anything else. When a profile already exists,
the command only changes its language (`language_switch.py`): the archive is not
read, and no question is asked again.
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
from job_application_agent.language import (
    LANGUAGES,
    set_language,
    tr,
    use_interface_language,
)
from job_application_agent.onboarding_questions import build_questions
from job_application_agent.paths import (
    ARCHIVE_CONTACT_PATH,
    ARCHIVE_FOLDER,
    PROFIL_PATH,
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
            tr(
                f"Aucune archive trouvée dans {folder.as_posix()}/. Dépose ton "
                "export LinkedIn (.zip) dans ce dossier, ou indique son chemin.",
                f"No archive found in {folder.as_posix()}/. Drop your LinkedIn "
                "export (.zip) in this folder, or give its path.",
            )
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
        raise InitError(
            tr(f"Fichier introuvable : {zip_path}", f"File not found: {zip_path}")
        )
    try:
        with zipfile.ZipFile(zip_path) as archive:
            names = archive.namelist()
    except zipfile.BadZipFile:
        raise InitError(
            tr(
                f"Ce fichier n'est pas une archive .zip valide : {zip_path}",
                f"This file is not a valid .zip archive: {zip_path}",
            )
        ) from None
    if not any(find_member(names, name) for name in ALLOWED_FILES):
        raise InitError(
            tr(
                f"Ce .zip ne ressemble pas à un export LinkedIn : {zip_path}",
                f"This .zip does not look like a LinkedIn export: {zip_path}",
            )
        )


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
        (len(data["experiences"]), tr("expérience(s)", "position(s)")),
        (len(data["education"]), tr("formation(s)", "education item(s)")),
        (len(data["skills"]), tr("compétence(s)", "skill(s)")),
        (len(data["certifications"]), tr("certification(s)", "certification(s)")),
        (len(data["projects"]), tr("projet(s)", "project(s)")),
        (len(data["languages"]), tr("langue(s)", "language(s)")),
    ]
    details = ", ".join(f"{count} {label}" for count, label in counts)
    path = output_path.as_posix()
    return tr(
        f"Profil lu : {details}. Écrit dans {path}",
        f"Profile read: {details}. Written in {path}",
    )


def change_language(language: str) -> str:
    """Change the language of an existing profile, and tell what was done."""
    # Imported here: `language_switch` reads the profile files, which the first
    # run does not need.
    from job_application_agent.language_switch import SwitchError, switch_language

    try:
        result = switch_language(language)
    except SwitchError as error:
        raise InitError(str(error)) from None
    set_language(language)
    advice = tr(
        "Pour ajouter un nouvel export LinkedIn, lance /update-profil. Pour changer "
        f"une réponse, modifie directement {PROFIL_PATH.as_posix()}.",
        "To bring in a newer LinkedIn export, run /update-profil. To change an "
        f"answer, edit {PROFIL_PATH.as_posix()} directly.",
    )
    if result.backup is None:
        done = tr(
            "Ton profil existe déjà, et il est déjà en français. Rien n'a changé.",
            "Your profile already exists, and it is already in English. Nothing "
            "has changed.",
        )
    else:
        done = tr(
            "Ton profil est maintenant en français : les titres, les libellés et les "
            "explications ont changé, pas ce que tu as écrit. Copie des anciens "
            f"fichiers : {result.backup.as_posix()}/",
            "Your profile is now in English: the titles, the labels and the "
            "explanations have changed, not what you wrote. Copy of the former "
            f"files: {result.backup.as_posix()}/",
        )
    return f"{done}\n{advice}"


def main(argv: list[str] | None = None) -> int:
    """Run the command and return its exit code (0 on success, 1 on error)."""
    use_utf8_output()
    use_interface_language()
    parser = argparse.ArgumentParser(
        prog="init-profil",
        description=tr(
            "Lit l'export LinkedIn et prépare la structure du profil.",
            "Reads the LinkedIn export and prepares the structure of the profile.",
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
        "--language",
        choices=LANGUAGES,
        help=tr(
            "langue de l'interface ; change celle d'un profil qui existe déjà",
            "interface language; changes the one of a profile that already exists",
        ),
    )
    args = parser.parse_args(argv)

    try:
        if args.language and PROFIL_PATH.exists():
            print(change_language(args.language))
            return 0
        if args.language:
            set_language(args.language)
        zip_path = args.archive or find_latest_archive(ARCHIVE_FOLDER)
        check_archive(zip_path)
        data = write_profile_data(zip_path, OUTPUT_PATH)
        write_json(build_questions(data), QUESTIONS_PATH)
    except InitError as error:
        print(error, file=sys.stderr)
        return 1

    print(tr(f"Archive : {zip_path}", f"Archive: {zip_path}"))
    print(summary(data, OUTPUT_PATH))
    path = QUESTIONS_PATH.as_posix()
    print(tr(f"Questions prêtes dans {path}", f"Questions ready in {path}"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
