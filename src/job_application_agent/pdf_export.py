"""Convert Word documents to PDF with LibreOffice (issue #28).

No AI is involved: LibreOffice runs on the computer of the user, with no
network. It is optional. Without it, the user gets the Word files only.

`uv run export-pdf <folder>` creates the PDF of every CV and cover letter of
an application whose Word file was changed since its PDF, so the user can
edit a document in Word and get an up-to-date PDF.
"""

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from pypdf import PdfReader
from pypdf.errors import PyPdfError

from job_application_agent.console import use_utf8_output
from job_application_agent.language import tr, use_interface_language
from job_application_agent.paths import APPLICATIONS_FOLDER

TIMEOUT = 180
# Where the installers put LibreOffice when it is not in the PATH.
KNOWN_PLACES = [
    Path(r"C:\Program Files\LibreOffice\program\soffice.exe"),
    Path(r"C:\Program Files (x86)\LibreOffice\program\soffice.exe"),
    Path("/Applications/LibreOffice.app/Contents/MacOS/soffice"),
]
DOCUMENTS = ("CV_*.docx", "LM_*.docx", "Cover_Letter_*.docx")


class PdfError(Exception):
    """The conversion failed: a plain message for the user."""


def find_soffice() -> str | None:
    """The LibreOffice command, or None when it is not installed."""
    for name in ("soffice", "libreoffice"):
        command = shutil.which(name)
        if command:
            return command
    for place in KNOWN_PLACES:
        if place.exists():
            return str(place)
    return None


def convert_to_pdf(docx_path: Path, pdf_path: Path, soffice: str) -> int:
    """Write the PDF of a Word file and return its number of pages.

    The conversion runs in a temporary folder, with its own LibreOffice
    profile: it works while the user has LibreOffice open, and a failure
    never leaves a broken PDF behind.
    """
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        work = Path(folder)
        # A copy: Word locks the file while the user has it open.
        source = work / "document.docx"
        try:
            shutil.copyfile(docx_path, source)
            subprocess.run(
                [
                    soffice,
                    f"-env:UserInstallation={(work / 'profile').as_uri()}",
                    "--headless",
                    "--convert-to",
                    "pdf",
                    "--outdir",
                    str(work),
                    str(source),
                ],
                check=True,
                capture_output=True,
                timeout=TIMEOUT,
            )
            result = work / "document.pdf"
            pages = len(PdfReader(result).pages)
        except (OSError, subprocess.SubprocessError, PyPdfError):
            raise PdfError(
                tr(
                    f"LibreOffice n'a pas pu convertir {docx_path.name} en PDF.",
                    f"LibreOffice could not convert {docx_path.name} to PDF.",
                )
            ) from None
        try:
            shutil.copyfile(result, pdf_path)
        except OSError:
            raise PdfError(
                tr(
                    f"Impossible d'écrire {pdf_path.name} : ferme-le s'il est ouvert, "
                    "puis recommence.",
                    f"{pdf_path.name} could not be written: close it if it is open, "
                    "then try again.",
                )
            ) from None
    return pages


def outdated(folder: Path) -> list[Path]:
    """The Word documents with no PDF, or changed since their PDF."""
    found = [path for pattern in DOCUMENTS for path in sorted(folder.glob(pattern))]
    return [
        path
        for path in found
        if not path.with_suffix(".pdf").exists()
        or path.stat().st_mtime > path.with_suffix(".pdf").stat().st_mtime
    ]


def main(argv: list[str] | None = None) -> int:
    """Run `export-pdf` and return its exit code (0 on success, 1 on error)."""
    use_utf8_output()
    use_interface_language()
    parser = argparse.ArgumentParser(
        prog="export-pdf",
        description=tr(
            "Recrée le PDF des CV et lettres modifiés dans Word.",
            "Creates again the PDF of the CVs and letters changed in Word.",
        ),
    )
    parser.add_argument(
        "folder",
        type=Path,
        help=tr("dossier de la candidature", "folder of the application"),
    )
    folder = parser.parse_args(argv).folder
    if folder.resolve().parent != APPLICATIONS_FOLDER.resolve() or not folder.is_dir():
        print(
            tr(
                f"Dossier introuvable : {folder.as_posix()}. Donne un dossier de "
                f"{APPLICATIONS_FOLDER.as_posix()}/.",
                f"Folder not found: {folder.as_posix()}. Give a folder of "
                f"{APPLICATIONS_FOLDER.as_posix()}/.",
            ),
            file=sys.stderr,
        )
        return 1
    soffice = find_soffice()
    if soffice is None:
        print(
            tr(
                "LibreOffice n'est pas installé : dans Word, utilise « Fichier », "
                "« Enregistrer sous », puis le format PDF.",
                'LibreOffice is not installed: in Word, use "File", "Save as", then '
                "the PDF format.",
            ),
            file=sys.stderr,
        )
        return 1
    documents = outdated(folder)
    if not documents:
        print(tr("Tous les PDF sont à jour.", "Every PDF is up to date."))
        return 0
    for document in documents:
        pdf_path = document.with_suffix(".pdf")
        # Read before the conversion: a change made meanwhile is not lost.
        changed = document.stat().st_mtime
        try:
            pages = convert_to_pdf(document, pdf_path, soffice)
        except PdfError as error:
            print(error, file=sys.stderr)
            return 1
        os.utime(pdf_path, (changed, changed))
        warning = ""
        if pages > 1:
            warning = tr(f" Attention : {pages} pages.", f" Warning: {pages} pages.")
        print(tr(f"{pdf_path.name} créé.", f"{pdf_path.name} created.") + warning)
    return 0


if __name__ == "__main__":
    sys.exit(main())
