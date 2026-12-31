"""Read the three profile files into one work file: `uv run read-profile`.

The first step of every application (issue #27). It reads `profil.md`,
`experiences.md` and `projets.md` as corrected by the user, and writes
`user_data/work/profile.json`, the only file the next steps read (offer
analysis #29, CV and cover letter #28). The format is described in
`docs/profile-reading.md`. No AI is called here.

The skills read this file, so the phone and the email are left out of it: they
go to `user_data/work/contact.json`, for the documents only (issue #103).

A line that is not understood is skipped and listed, and the command goes
on. Only a file that cannot be read at all stops it. The result of a former
run is then deleted, so that the next steps never use an outdated profile.

A profile that is not reviewed, or that has values to complete, gives one line
that never blocks (issue #107). `check-ready` gives the details. The points and
sentences left out of every CV because of `[XX ?]` are named (issue #127).

`--new-application` also clears the work files of the previous application, and
`--resume <folder>` puts back those of an application already analysed (issue
#130, see `work_files.py`). Without an option, these files never change: the
user may correct their profile in the middle of an application.
"""

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from job_application_agent.console import use_utf8_output
from job_application_agent.contact import split_contact
from job_application_agent.entries_reader import read_experiences, read_projects
from job_application_agent.language import (
    ENGLISH,
    current_language,
    tr,
    use_interface_language,
)
from job_application_agent.paths import (
    CONTACT_PATH,
    EXPERIENCES_PATH,
    PROFIL_PATH,
    PROFILE_PATH,
    PROJECTS_PATH,
)
from job_application_agent.profile_reader import ReadError, ReadWarning, read_profil
from job_application_agent.readiness import find_gaps, short_message
from job_application_agent.work_files import (
    ResumeError,
    find_application,
    resume,
    start_new,
)

MAX_LEFT_OUT_SHOWN = 5


def read_profile(root: Path = Path(".")) -> tuple[dict[str, Any], list[ReadWarning]]:
    """The whole profile, and the lines skipped in the three files.

    When several files cannot be read, the error lists all of them.
    """
    readers = {
        PROFIL_PATH: read_profil,
        EXPERIENCES_PATH: read_experiences,
        PROJECTS_PATH: read_projects,
    }
    results: dict[Path, Any] = {}
    errors = []
    for path, read in readers.items():
        try:
            results[path] = read(root / path, path.as_posix())
        except ReadError as error:
            errors.append(str(error))
    if errors:
        raise ReadError("\n".join(errors))

    profil, warnings = results[PROFIL_PATH]
    experiences_front, experiences, experiences_warnings = results[EXPERIENCES_PATH]
    projects_front, projects, projects_warnings = results[PROJECTS_PATH]
    profile = {
        **profil,
        "front_matter": {
            "profil": profil["front_matter"],
            "experiences": experiences_front,
            "projects": projects_front,
        },
        "experiences": experiences,
        "projects": projects,
    }
    return profile, [*warnings, *experiences_warnings, *projects_warnings]


def counted(number: int, singular: str) -> str:
    """`(2, "projet")` gives `"2 projets"`, `(0, "skill")` gives `"0 skills"`."""
    if current_language() == ENGLISH:
        return f"{number} {singular}{'' if number == 1 else 's'}"
    return f"{number} {singular}{'s' if number > 1 else ''}"


def left_out_message(left_out: list[ReadWarning]) -> str:
    """What `[XX ?]` keeps out of every CV, and what to do about it."""
    lines = [
        tr(
            "Écarté de tes CV, car il manque un chiffre :",
            "Left out of your CVs, because a figure is missing:",
        )
    ]
    lines += [f"- {warning}" for warning in left_out[:MAX_LEFT_OUT_SHOWN]]
    others = len(left_out) - MAX_LEFT_OUT_SHOWN
    if others > 0:
        rest = counted(others, tr("autre", "other"))
        lines.append(
            tr(
                f"- et {rest} : `uv run check-ready`",
                f"- and {rest}: `uv run check-ready`",
            )
        )
    lines.append(
        tr(
            "Mets le vrai chiffre, ou réécris la phrase sans lui.",
            "Write the real figure, or rewrite the sentence without it.",
        )
    )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    """Run the command and return its exit code (0 on success, 1 on error)."""
    use_utf8_output()
    use_interface_language()
    parser = argparse.ArgumentParser(
        prog="read-profile",
        description=tr(
            "Lit profil.md, experiences.md et projets.md, et écrit "
            f"{PROFILE_PATH.as_posix()} pour les étapes suivantes.",
            "Reads profil.md, experiences.md and projets.md, and writes "
            f"{PROFILE_PATH.as_posix()} for the next steps.",
        ),
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--new-application",
        action="store_true",
        help=tr(
            "vide aussi les fichiers de travail de la candidature précédente",
            "also clears the work files of the former application",
        ),
    )
    group.add_argument(
        "--resume",
        metavar=tr("DOSSIER", "FOLDER"),
        help=tr(
            "reprend une candidature déjà analysée",
            "resumes an application already analyzed",
        ),
    )
    args = parser.parse_args(argv)

    try:
        folder = find_application(args.resume) if args.resume else None
    except ResumeError as error:
        print(error, file=sys.stderr)
        return 1
    try:
        profile, warnings = read_profile()
    except ReadError as error:
        PROFILE_PATH.unlink(missing_ok=True)
        CONTACT_PATH.unlink(missing_ok=True)
        print(error, file=sys.stderr)
        return 1

    without_contact, contact = split_contact(profile)
    PROFILE_PATH.parent.mkdir(parents=True, exist_ok=True)
    for path, data in ((CONTACT_PATH, contact), (PROFILE_PATH, without_contact)):
        path.write_text(
            json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    counts = ", ".join(
        [
            counted(len(profile["experiences"]), tr("expérience", "position")),
            counted(len(profile["projects"]), tr("projet", "project")),
            counted(len(profile["skills"]), tr("compétence", "skill")),
        ]
    )
    path = PROFILE_PATH.as_posix()
    print(tr(f"{path} écrit : {counts}.", f"{path} written: {counts}."))
    started = []
    if folder is not None:
        started = resume(folder)
    elif args.new_application:
        started = start_new()
    if started:
        print("\n".join(started))
    skipped = [warning for warning in warnings if not warning.missing_figure]
    left_out = [warning for warning in warnings if warning.missing_figure]
    if skipped:
        print(tr("\nÀ vérifier dans tes fichiers :", "\nTo check in your files:"))
        print("\n".join(f"- {warning}" for warning in skipped))
    if left_out:
        print(f"\n{left_out_message(left_out)}")
    message = short_message(find_gaps())
    if message:
        print(f"\n{message}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
