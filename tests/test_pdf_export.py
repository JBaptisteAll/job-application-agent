"""Tests for `export-pdf` (issue #28). LibreOffice is replaced by a fake."""

import os
import subprocess
from pathlib import Path

import pytest
from pypdf import PdfWriter

from job_application_agent import pdf_export
from job_application_agent.paths import APPLICATIONS_FOLDER
from job_application_agent.pdf_export import PdfError, convert_to_pdf, main

FOLDER = APPLICATIONS_FOLDER / "exemple-sa_2026-12-16"


def fake_soffice(pages: int = 1):
    """A conversion that writes a blank PDF next to the copied document."""

    def run(command: list[str], **options) -> None:
        writer = PdfWriter()
        for _ in range(pages):
            writer.add_blank_page(width=100, height=100)
        writer.write(Path(command[-1]).with_suffix(".pdf"))

    return run


@pytest.fixture
def folder(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    FOLDER.mkdir(parents=True)
    for name in ("CV_Camille_Martin.docx", "LM_Camille_Martin.docx", "~$CV.docx"):
        (FOLDER / name).write_bytes(b"word")
    monkeypatch.setattr(pdf_export, "find_soffice", lambda: "soffice")
    monkeypatch.setattr(pdf_export.subprocess, "run", fake_soffice())
    return FOLDER


def test_only_the_missing_and_the_changed_pdf_are_created(folder, capsys):
    assert main([str(folder)]) == 0
    assert capsys.readouterr().out == (
        "CV_Camille_Martin.pdf créé.\nLM_Camille_Martin.pdf créé.\n"
    )
    assert main([str(folder)]) == 0
    assert capsys.readouterr().out == "Tous les PDF sont à jour.\n"
    word = folder / "LM_Camille_Martin.docx"
    later = word.stat().st_mtime + 10
    os.utime(word, (later, later))
    assert main([str(folder)]) == 0
    assert capsys.readouterr().out == "LM_Camille_Martin.pdf créé.\n"


def test_a_letter_in_english_is_found(folder, capsys):
    (folder / "Cover_Letter_Camille_Martin.docx").write_bytes(b"word")
    assert main([str(folder)]) == 0
    assert "Cover_Letter_Camille_Martin.pdf créé." in capsys.readouterr().out


def test_a_document_of_several_pages_is_flagged(folder, capsys, monkeypatch):
    monkeypatch.setattr(pdf_export.subprocess, "run", fake_soffice(pages=2))
    main([str(folder)])
    assert "CV_Camille_Martin.pdf créé. Attention : 2 pages." in capsys.readouterr().out


def test_without_libreoffice_the_user_is_told_how_to_do_it(folder, capsys, monkeypatch):
    monkeypatch.setattr(pdf_export, "find_soffice", lambda: None)
    assert main([str(folder)]) == 1
    assert "« Enregistrer sous »" in capsys.readouterr().err


@pytest.mark.parametrize("path", ["ailleurs", "user_data/applications/inconnu", "."])
def test_only_the_folder_of_an_application_is_accepted(folder, capsys, path):
    assert main([path]) == 1
    assert "Dossier introuvable" in capsys.readouterr().err


def test_a_failed_conversion_keeps_the_former_pdf(folder, monkeypatch):
    def fail(command: list[str], **options) -> None:
        raise subprocess.CalledProcessError(1, command)

    monkeypatch.setattr(pdf_export.subprocess, "run", fail)
    former = folder / "CV_Camille_Martin.pdf"
    former.write_bytes(b"former")
    with pytest.raises(PdfError, match="n'a pas pu convertir"):
        convert_to_pdf(folder / "CV_Camille_Martin.docx", former, "soffice")
    assert former.read_bytes() == b"former"
