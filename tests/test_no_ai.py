"""Archive parsing must stay free of any AI call (issues #21 to #29).

The archive is read, cleaned and structured by plain code, so the result is
the same on every run and no personal data leaves the computer at this step.
This test reads the imports of the modules and only accepts the standard
library modules listed below, plus the project modules that it also checks.
Any other import, such as an AI client, fails the test.
"""

import ast
from pathlib import Path

import pytest

SRC = Path(__file__).parents[1] / "src" / "job_application_agent"

ALLOWED_IMPORTS = {
    "argparse",
    "collections",
    "contextlib",
    "copy",
    "csv",
    "dataclasses",
    "datetime",
    "hashlib",
    "html",
    "io",
    "json",
    "pathlib",
    "re",
    "sys",
    "tomllib",
    "typing",
    "unicodedata",
    "urllib",
    "zipfile",
    # Modules of this project, themselves checked by this test.
    "job_application_agent",
}


# Document readers allowed in one module only: they read the former cover
# letters of the user (#76), with no AI and no network. `offer_page.py` is the
# only module that goes online: it downloads the public page of one job offer
# and sends nothing about the user (#29).
EXTRA_IMPORTS = {
    "style_sources.py": {"docx", "pypdf"},
    "offer_page.py": {"http"},
    # `pdf_export.py` starts LibreOffice on the computer of the user (#28).
    "pdf_export.py": {"os", "pypdf", "shutil", "subprocess", "tempfile"},
    "generate_documents.py": {"shutil", "tempfile"},
    # It reads the PDF files that the agent created (#33), and asks Git for the
    # files of the repository (#34).
    "personal_data.py": {"pypdf", "subprocess"},
    # Copies the texts of an application, on this computer only (#130).
    "work_files.py": {"shutil"},
    # Reads a copy of the new files before writing them (#55).
    "language_switch.py": {"tempfile"},
}


def imported_modules(path: Path) -> set[str]:
    """Return the top-level names of every module imported by `path`."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    modules = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            modules.add(node.module.split(".")[0])
    return modules


@pytest.mark.parametrize(
    "module",
    [
        "archive.py",
        "labels.py",
        "language.py",
        "language_switch.py",
        "markers.py",
        "cleaning.py",
        "profile_data.py",
        "profile_links.py",
        "work_files.py",
        "init_profile.py",
        "onboarding_answers.py",
        "profile_writer.py",
        "profile_reader.py",
        "identifiers.py",
        "entries_writer.py",
        "entries_reader.py",
        "write_profile.py",
        "read_profile.py",
        "scoring.py",
        "offer_facts.py",
        "offer_proofs.py",
        "offer_readings.py",
        "offer_analysis.py",
        "offer_report.py",
        "offer_page.py",
        "open_elements.py",
        "offer_links.py",
        "robots.py",
        "text_checks.py",
        "fact_checks.py",
        "readiness.py",
        "onboarding_questions.py",
        "console.py",
        "paths.py",
        "style_sources.py",
        "document_checks.py",
        "cv_content.py",
        "letter_rules.py",
        "letter_content.py",
        "page_fit.py",
        "pdf_export.py",
        "generate_documents.py",
        "fictional_archive.py",
        "personal_data.py",
    ],
)
def test_module_imports_only_the_standard_library(module):
    allowed = ALLOWED_IMPORTS | EXTRA_IMPORTS.get(module, set())
    assert imported_modules(SRC / module) <= allowed
