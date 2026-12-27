"""The properties of the Word files name the user, not python-docx (#122)."""

import json
import zipfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from docx import Document

from job_application_agent.cover_letter import render_cover_letter
from job_application_agent.cv import render_cv

FIXTURES = Path(__file__).parent / "fixtures"
DOCUMENTS = [
    (render_cv, "cv_fictif.json", "fr", "CV Camille Martin, "),
    (render_cv, "cv_fictif.json", "en", "CV Camille Martin, "),
    (
        render_cover_letter,
        "lettre_fictive.json",
        "fr",
        "Lettre de motivation Camille Martin, ",
    ),
    (render_cover_letter, "lettre_fictive.json", "en", "Cover letter Camille Martin, "),
]


@pytest.mark.parametrize(("render", "fixture", "language", "title"), DOCUMENTS)
def test_the_properties_name_the_user(tmp_path, render, fixture, language, title):
    content = json.loads((FIXTURES / fixture).read_text(encoding="utf-8"))
    path = render(content, tmp_path / "document.docx", language)
    properties = Document(path).core_properties
    assert properties.author == properties.last_modified_by == "Camille Martin"
    assert properties.title.startswith(title)
    assert properties.title.endswith(content.get("titre_cv") or content["titre"])
    assert properties.comments == ""
    now = datetime.now(UTC)
    assert now - timedelta(minutes=5) < properties.created <= now
    assert properties.modified == properties.created


@pytest.mark.parametrize(("render", "fixture", "language", "title"), DOCUMENTS)
def test_nothing_of_python_docx_is_left(tmp_path, render, fixture, language, title):
    content = json.loads((FIXTURES / fixture).read_text(encoding="utf-8"))
    path = render(content, tmp_path / "document.docx", language)
    with zipfile.ZipFile(path) as archive:
        assert "docProps/thumbnail.jpeg" not in archive.namelist()
        assert b"python-docx" not in archive.read("docProps/core.xml")
