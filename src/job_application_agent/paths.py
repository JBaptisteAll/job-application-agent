"""Every path of a personal file, in one place (issue #81).

All the personal files of the user live in `user_data/`, so the repository
root only holds code, the user knows where their files are, and Git and the
pre-commit hook protect them with a single rule:

    user_data/
    ├── profil.md, experiences.md, projets.md   the profile, reviewed by the user
    ├── regles_lettre.md   the cover letter rules, edited by the user
    ├── archive_snapshot.json   the profile data the profile was written from
    ├── linkedin_export/   the LinkedIn export (.zip), dropped by the user
    ├── cover_letters/     former cover letters, dropped by the user (optional)
    ├── work/              work files of the commands
    ├── backups/           the profile files before a change of language
    ├── applications/      one folder per application: CV, cover letter, analysis
    └── evaluation/        real offers to measure the reading of the AI (optional)

`user_data/`, `linkedin_export/` and `cover_letters/` exist from the first
clone: each holds a `README.md`, the only files of `user_data/` kept by Git.
The other folders are created by the commands.

Every module imports its paths from here: renaming a folder changes one line.
"""

from datetime import date
from pathlib import Path

from job_application_agent.identifiers import slugify

USER_DATA = Path("user_data")

# Folders where the user drops files.
ARCHIVE_FOLDER = USER_DATA / "linkedin_export"
COVER_LETTERS_FOLDER = USER_DATA / "cover_letters"

# Work files written by the commands and the `/init-profil` skill.
WORK = USER_DATA / "work"
PROFILE_DATA_PATH = WORK / "profile_data.json"
# The phone and the email of the archive, which the AI must not read (#103).
ARCHIVE_CONTACT_PATH = WORK / "archive_contact.json"
QUESTIONS_PATH = WORK / "questions.json"
ANSWERS_PATH = WORK / "onboarding_answers.json"
AI_TEXTS_PATH = WORK / "ai_texts.json"
STYLE_SOURCES_PATH = WORK / "style_sources.json"
UPDATE_CHANGES_PATH = WORK / "update_changes.json"
UPDATE_REPORT_PATH = WORK / "update_report.md"

# The three profile files read by `read-profile`, for every application (#27).
PROFILE_PATH = WORK / "profile.json"
# The phone and the email of `profil.md`, which the AI must not read (#103).
CONTACT_PATH = WORK / "contact.json"

# A job offer being analysed: its link, its text and the facts read by the AI (#29).
OFFER_URL_PATH = WORK / "offer_url.txt"
OFFER_HIDDEN_PATH = WORK / "offer_hidden.txt"
OFFER_PATH = WORK / "offer.txt"
OFFER_FACTS_PATH = WORK / "offer_facts.json"

# What the AI chose and wrote for the CV and the cover letter of an offer (#28).
APPLICATION_TEXTS_PATH = WORK / "application_texts.json"
# The text of both documents, for the second reading.
PREVIEW_PATH = WORK / "preview.md"

# The files of one application, cleared when another one starts (#130).
APPLICATION_WORK_PATHS = [
    OFFER_URL_PATH,
    OFFER_HIDDEN_PATH,
    OFFER_PATH,
    OFFER_FACTS_PATH,
    APPLICATION_TEXTS_PATH,
    PREVIEW_PATH,
]

# The three profile files, reviewed and edited by the user.
PROFIL_PATH = USER_DATA / "profil.md"
EXPERIENCES_PATH = USER_DATA / "experiences.md"
PROJECTS_PATH = USER_DATA / "projets.md"

# The cover letter rules of the user, created from the default file (#62).
LETTER_RULES_PATH = USER_DATA / "regles_lettre.md"

# The profile data `write-profile` used, kept outside `work/` so that it
# survives cleanups. `update-profil` compares a newer archive with it (#24).
SNAPSHOT_PATH = USER_DATA / "archive_snapshot.json"

# The profile files, copied before a change of language (#55).
BACKUPS_FOLDER = USER_DATA / "backups"

# Real offers used to measure the reading of the AI, and every report (#32).
PRIVATE_EVALUATION_FOLDER = USER_DATA / "evaluation"
EVALUATION_RESULTS_FOLDER = PRIVATE_EVALUATION_FOLDER / "results"
READINGS_FOLDER = WORK / "readings"

# One folder per application (milestone 5).
APPLICATIONS_FOLDER = USER_DATA / "applications"
UNKNOWN_COMPANY = "entreprise"
# The files of an application folder written by the analysis (#29).
OFFER_NAME = "offer.txt"
ANALYSIS_NAME = "analysis.json"
# The full analysis, for the user: `analyse.md`, then `analyse_v2.md` (#101).
REPORT_STEM = "analyse"
# The choices and texts of the last version of the documents (#28).
TEXTS_NAME = "application_texts.json"
# Texts that never became documents, kept when another application starts (#130).
DRAFT_STEM = "application_texts_draft"


def application_folder(
    company: str | None, day: date, root: Path = APPLICATIONS_FOLDER
) -> Path:
    """The folder of a new application: `<company>_<YYYY-MM-DD>`.

    `("Leroy Merlin", 2026-12-08)` gives `leroy-merlin_2026-12-08`. The date
    comes year first, so folders sort by date. A second application to the
    same company on the same day gets `_2`, then `_3`: no application ever
    replaces another. The folder is not created here.
    """
    name = f"{slugify(company) or UNKNOWN_COMPANY}_{day.isoformat()}"
    folder = root / name
    number = 2
    while folder.exists():
        folder = root / f"{name}_{number}"
        number += 1
    return folder
