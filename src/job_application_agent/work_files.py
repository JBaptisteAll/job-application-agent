"""Start an application with clean work files (issue #130).

`user_data/work/` holds one application at a time. The files of the previous
one stayed there, and the AI read them before it wrote the new ones: a sentence
written for another company could come back in the new letter.

- `start_new` clears them when a new application starts. Texts that are not in
  the folder of their application yet are kept there first, as a draft.
- `resume` does the same, then puts back the offer, its facts and the latest
  texts of an application already analysed.

Nothing in `user_data/applications/` is ever deleted or replaced. Only an offer
that was never analysed is lost: it has no folder yet.

No AI is called here.
"""

import json
import shutil
from pathlib import Path
from typing import Any

from job_application_agent.language import tr
from job_application_agent.paths import (
    ANALYSIS_NAME,
    APPLICATION_TEXTS_PATH,
    APPLICATION_WORK_PATHS,
    APPLICATIONS_FOLDER,
    DRAFT_STEM,
    OFFER_FACTS_PATH,
    OFFER_NAME,
    OFFER_PATH,
    TEXTS_NAME,
    WORK,
)


class ResumeError(Exception):
    """A folder that cannot be resumed, shown to the user as a message."""


def read_object(path: Path) -> dict[str, Any] | None:
    """A JSON object, or None when the file is missing or cannot be read."""
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (FileNotFoundError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def is_application(folder: Path) -> bool:
    """Whether this folder is one application, directly in `applications/`."""
    inside = folder.resolve().parent == APPLICATIONS_FOLDER.resolve()
    return inside and (folder / ANALYSIS_NAME).is_file()


def saved_texts(folder: Path) -> list[Path]:
    """The texts kept in a folder: the last version and the drafts."""
    paths = [folder / TEXTS_NAME, *folder.glob(f"{DRAFT_STEM}*.json")]
    return [path for path in paths if path.is_file()]


def keep_draft() -> Path | None:
    """Copy the texts of the work folder to their application, if they are new.

    A former draft is never replaced: the next one gets `_2`, then `_3`.
    """
    texts = read_object(APPLICATION_TEXTS_PATH)
    name = texts.get("folder") if texts else None
    if not isinstance(name, str) or not name.strip():
        return None
    folder = APPLICATIONS_FOLDER / name
    if not is_application(folder):
        return None
    if any(read_object(path) == texts for path in saved_texts(folder)):
        return None
    draft = folder / f"{DRAFT_STEM}.json"
    number = 2
    while draft.exists():
        draft = folder / f"{DRAFT_STEM}_{number}.json"
        number += 1
    shutil.copyfile(APPLICATION_TEXTS_PATH, draft)
    return draft


def start_new() -> list[str]:
    """Clear the files of the previous application. Returns what to show."""
    draft = keep_draft()
    for path in APPLICATION_WORK_PATHS:
        path.unlink(missing_ok=True)
    if draft is None:
        return []
    return [
        tr(
            f"Brouillon de la candidature précédente gardé : {draft.as_posix()}",
            f"Draft of the former application kept: {draft.as_posix()}",
        )
    ]


def find_application(given: str) -> Path:
    """The folder given by the user: its path, or its name alone."""
    for folder in (Path(given), APPLICATIONS_FOLDER / given):
        if is_application(folder):
            return APPLICATIONS_FOLDER / folder.resolve().name
    raise ResumeError(
        tr(
            f"Aucune analyse dans {given}. Donne un dossier de "
            f"{APPLICATIONS_FOLDER.as_posix()}/.",
            f"No analysis in {given}. Give a folder of "
            f"{APPLICATIONS_FOLDER.as_posix()}/.",
        )
    )


def resume(folder: Path) -> list[str]:
    """Put back the work files of an application. Returns what to show."""
    shown = start_new()
    WORK.mkdir(parents=True, exist_ok=True)
    if (folder / OFFER_NAME).is_file():
        shutil.copyfile(folder / OFFER_NAME, OFFER_PATH)
    facts = (read_object(folder / ANALYSIS_NAME) or {}).get("facts")
    if facts:
        OFFER_FACTS_PATH.write_text(
            json.dumps(facts, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    shown.append(
        tr(
            f"Candidature reprise : {folder.as_posix()}",
            f"Application resumed: {folder.as_posix()}",
        )
    )
    texts = max(
        saved_texts(folder), key=lambda path: path.stat().st_mtime_ns, default=None
    )
    if texts is None:
        shown.append(tr("Textes : aucun", "Texts: none"))
        return shown
    shutil.copyfile(texts, APPLICATION_TEXTS_PATH)
    if texts.name == TEXTS_NAME:
        shown.append(
            tr(
                "Textes : dernière version des documents",
                "Texts: last version of the documents",
            )
        )
    else:
        shown.append(
            tr(
                "Textes : brouillon, pas encore transformé en documents",
                "Texts: draft, not turned into documents yet",
            )
        )
    return shown
