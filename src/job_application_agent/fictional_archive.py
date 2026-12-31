"""Create the LinkedIn export of an invented person (issue #33).

`uv run fictional-archive` reads `evaluation/linkedin_export.toml`, the export
of Camille Exemple written as text, and creates a `.zip` like the one sent by
LinkedIn. The whole flow can then be tried without any real data. The `.zip`
itself is never in the repository: Git refuses every `.zip` and `.csv`.

By default, the `.zip` goes in `user_data/linkedin_export/`, where `/init-profil`
looks for it. `/init-profil` takes the most recent export and writes the
profile files, so the command stops when `user_data/` already holds a profile or
another export: the data of a real user is never mixed with the fictional one.
`uv run fictional-archive <folder>` creates the `.zip` in another folder.

No AI is called here. A tool to develop the project, not for its
users: its messages stay in French.
"""

import argparse
import csv
import io
import sys
import tomllib
import zipfile
from pathlib import Path
from typing import Any

from job_application_agent.console import use_utf8_output
from job_application_agent.paths import (
    ARCHIVE_FOLDER,
    EXPERIENCES_PATH,
    PROFIL_PATH,
    PROJECTS_PATH,
)

SOURCE_PATH = Path("evaluation") / "linkedin_export.toml"
# The date is the one of `evaluation/profile.json`.
ARCHIVE_NAME = "Complete_LinkedInDataExport_12-01-2026.zip"
# Written in the `.zip`, so that the same text always gives the same file.
FILE_DATE = (2026, 12, 1, 0, 0, 0)
NOTES = "notes"


class FictionalArchiveError(Exception):
    """An expected problem, shown to the user as a plain message."""


def csv_text(rows: list[dict[str, str]], notes: str | None = None) -> str:
    """The text of one CSV file, with its notes before the header, if any.

    The columns are the keys of the rows, in the order they first appear.
    """
    columns = list(dict.fromkeys(column for row in rows for column in row))
    output = io.StringIO()
    if notes:
        csv.writer(output, lineterminator="\n").writerows([["Notes:"], [notes], []])
    writer = csv.DictWriter(output, columns, restval="", lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue()


def read_source(path: Path) -> dict[str, str]:
    """The name and the text of each CSV file of the fictional export."""
    try:
        source: dict[str, Any] = tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise FictionalArchiveError(
            f"Fichier introuvable : {path.as_posix()}. Lance la commande depuis la "
            "racine du dépôt."
        ) from None
    except tomllib.TOMLDecodeError as error:
        raise FictionalArchiveError(
            f"Fichier illisible : {path.as_posix()} ({error})"
        ) from None
    notes = source.pop(NOTES, {})
    return {name: csv_text(rows, notes.get(name)) for name, rows in source.items()}


def write_archive(files: dict[str, str], zip_path: Path) -> None:
    """Create the `.zip`, with every file at its root, as LinkedIn does."""
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path, "w") as archive:
        for name, text in files.items():
            info = zipfile.ZipInfo(name, FILE_DATE)
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, text.encode("utf-8"))


def personal_files() -> list[Path]:
    """The profile and the exports of `user_data/`, out of the fictional one."""
    profile = [PROFIL_PATH, EXPERIENCES_PATH, PROJECTS_PATH]
    exports = sorted(ARCHIVE_FOLDER.rglob("*.zip")) if ARCHIVE_FOLDER.is_dir() else []
    return [path for path in profile if path.exists()] + [
        path for path in exports if path != ARCHIVE_FOLDER / ARCHIVE_NAME
    ]


def check_user_data(folder: Path) -> None:
    """Stop when the `.zip` would join the data of a real user."""
    if not folder.resolve().is_relative_to(ARCHIVE_FOLDER.resolve()):
        return
    if found := personal_files():
        names = "\n".join(f"- {path.as_posix()}" for path in found)
        raise FictionalArchiveError(
            "Rien n'a été créé : user_data/ contient déjà un profil ou un export.\n"
            f"{names}\n"
            "Pour essayer l'outil avec le profil inventé, clone le dépôt dans un "
            "autre dossier, puis relance la commande."
        )


def main(argv: list[str] | None = None) -> int:
    """Run the command and return its exit code (0 on success, 1 on error)."""
    use_utf8_output()
    parser = argparse.ArgumentParser(
        prog="fictional-archive",
        description="Crée l'export LinkedIn d'une personne inventée, pour essayer "
        "l'outil sans aucune vraie donnée.",
    )
    parser.add_argument(
        "folder",
        nargs="?",
        type=Path,
        default=ARCHIVE_FOLDER,
        help=f"dossier du .zip (par défaut : {ARCHIVE_FOLDER.as_posix()}/)",
    )
    args = parser.parse_args(argv)

    zip_path = args.folder / ARCHIVE_NAME
    try:
        check_user_data(args.folder)
        files = read_source(SOURCE_PATH)
        write_archive(files, zip_path)
    except FictionalArchiveError as error:
        print(error, file=sys.stderr)
        return 1

    print(f"Export de Camille Exemple créé : {zip_path.as_posix()}")
    print(f"{len(files)} fichiers, aucune vraie donnée.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
