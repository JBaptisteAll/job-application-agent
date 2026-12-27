"""Personal data never reaches the repository (issue #81).

Two independent rules protect `user_data/`: the `.gitignore`, and the
`forbid-personal-data` pre-commit hook, which also stops a forced
`git add -f`. Both keep only the three `README.md` files of `user_data/`.
"""

import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]

KEPT = [
    "user_data/README.md",
    "user_data/linkedin_export/README.md",
    "user_data/cover_letters/README.md",
    "src/job_application_agent/paths.py",
    "docs/onboarding.md",
    "evaluation/linkedin_export.toml",
    "src/job_application_agent/templates/cv_template.docx",
    "src/job_application_agent/templates/cover_letter_template.docx",
]
PERSONAL = [
    "user_data/profil.md",
    "user_data/experiences.md",
    "user_data/projets.md",
    "user_data/linkedin_export/Complete_LinkedInDataExport_12-02-2026.zip",
    "user_data/linkedin_export/notes.txt",
    "user_data/cover_letters/lettre_exemple.docx",
    "user_data/work/profile_data.json",
    "user_data/work/contact.json",
    "user_data/work/archive_contact.json",
    "user_data/applications/exemple-sa_2026-12-08/CV_Exemple.docx",
    "user_data/applications/README.md",
    "Complete_LinkedInDataExport_12-02-2026.zip",
    "export/Connections.csv",
    "evaluation/Complete_LinkedInDataExport_12-01-2026.zip",
    # A CV, a letter or a list of contacts, wherever it is (#34).
    "CV_Camille_Exemple.pdf",
    "docs/LM_Camille_Exemple.docx",
    "docs/lettre.doc",
    "contacts.xlsx",
    "evaluation/offres.xls",
    "src/job_application_agent/templates/cv_camille.docx",
    "tests/src/job_application_agent/templates/cv_template.docx",
]


def hook_pattern() -> re.Pattern:
    """The `files` pattern of the `forbid-personal-data` hook."""
    config = (ROOT / ".pre-commit-config.yaml").read_text(encoding="utf-8")
    hook = config.split("id: forbid-personal-data", 1)[1]
    return re.compile(re.search(r"files: '(.+)'", hook).group(1))


@pytest.mark.parametrize("path", PERSONAL)
def test_hook_blocks_personal_files(path):
    assert hook_pattern().search(path)


@pytest.mark.parametrize("path", KEPT)
def test_hook_lets_the_readmes_and_the_code_through(path):
    assert not hook_pattern().search(path)


def is_ignored(path: str) -> bool:
    result = subprocess.run(
        ["git", "check-ignore", "--quiet", "--no-index", path],
        cwd=ROOT,
        check=False,
    )
    return result.returncode == 0


needs_git = pytest.mark.skipif(
    shutil.which("git") is None or not (ROOT / ".git").exists(),
    reason="needs git and a clone of the repository",
)


def test_hook_blocks_an_extension_in_capitals():
    assert hook_pattern().search("Connections.CSV")
    assert hook_pattern().search("CV_Camille_Exemple.PDF")


@needs_git
@pytest.mark.parametrize("path", PERSONAL)
def test_gitignore_ignores_personal_files(path):
    assert is_ignored(path)


@needs_git
@pytest.mark.parametrize("path", KEPT)
def test_gitignore_keeps_the_readmes_and_the_code(path):
    assert not is_ignored(path)


@pytest.mark.parametrize(
    "readme",
    [
        "user_data/README.md",
        "user_data/linkedin_export/README.md",
        "user_data/cover_letters/README.md",
    ],
)
def test_the_folders_where_the_user_drops_files_exist(readme):
    assert (ROOT / readme).is_file()
