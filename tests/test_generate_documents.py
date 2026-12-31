"""Tests for `generate-documents` (issue #28). Every value is fictional."""

import copy
import json
import os
from datetime import date

import pytest
from docx import Document
from pypdf import PdfReader
from test_cv_content import ANALYSIS, CHOICES, PROFILE
from test_letter_content import BODY, OFFER

from job_application_agent import generate_documents
from job_application_agent.contact import split_contact
from job_application_agent.generate_documents import document_names, main
from job_application_agent.paths import (
    APPLICATION_TEXTS_PATH,
    APPLICATIONS_FOLDER,
    CONTACT_PATH,
    LETTER_RULES_PATH,
    PREVIEW_PATH,
    PROFILE_PATH,
    WORK,
)
from job_application_agent.pdf_export import PdfError, find_soffice

FOLDER = APPLICATIONS_FOLDER / "exemple-voyages_2026-12-16"
NAME = "Camille_Martin_Data_Analyst"
TEXTS = {
    "folder": FOLDER.name,
    "cv": CHOICES,
    "letter": {"body": BODY, "recruiter": None, "city": "Villeurbanne"},
}


def make_analysis() -> dict:
    analysis = copy.deepcopy(ANALYSIS) | {
        "company": "Exemple Voyages",
        "decision": {"choice": "apply", "date": "2026-12-16", "reason": None},
        "gaps": [
            {
                "type": "skill",
                "gap": "Snowflake",
                "level": "required",
                "profile": None,
            }
        ],
    }
    analysis["facts"] |= {
        "experience": {"matching": ["exemple-2025-03"]},
        "business": {"experience": None},
    }
    return analysis


def write(path, content) -> None:
    text = content if isinstance(content, str) else json.dumps(content)
    path.write_text(text, encoding="utf-8")


def write_profile(profile) -> None:
    """The two files of `read-profile`: the contact details are apart (#103)."""
    without_contact, contact = split_contact(profile)
    write(PROFILE_PATH, without_contact)
    write(CONTACT_PATH, contact)


@pytest.fixture
def folder(tmp_path, monkeypatch):
    """An application ready to be generated, on a computer without LibreOffice."""
    monkeypatch.chdir(tmp_path)
    WORK.mkdir(parents=True)
    FOLDER.mkdir(parents=True)
    write_profile(PROFILE)
    write(FOLDER / "analysis.json", make_analysis())
    write(FOLDER / "offer.txt", OFFER)
    write(APPLICATION_TEXTS_PATH, TEXTS)
    monkeypatch.setattr(generate_documents, "find_soffice", lambda: None)
    monkeypatch.setattr(generate_documents, "today", lambda: date(2026, 12, 16))
    return FOLDER


def names(folder) -> list[str]:
    return sorted(path.name for path in folder.iterdir())


def set_pages(monkeypatch, pages_of_cv, pages_of_letter=lambda letter: 1) -> None:
    """A fake LibreOffice that counts the pages from the content."""

    def count(render, content, language, soffice) -> int:
        return (pages_of_cv if "experiences" in content else pages_of_letter)(content)

    def convert(docx, pdf, soffice) -> int:
        pdf.write_bytes(b"pdf")
        return 1

    monkeypatch.setattr(generate_documents, "find_soffice", lambda: "soffice")
    monkeypatch.setattr(generate_documents, "count_pages", count)
    monkeypatch.setattr(generate_documents, "convert_to_pdf", convert)


# --- The files ------------------------------------------------------------------------


def test_the_word_files_are_written_next_to_the_analysis(folder, capsys):
    assert main([str(folder)]) == 0
    assert names(folder) == [
        f"CV_{NAME}.docx",
        f"LM_{NAME}.docx",
        "analysis.json",
        "application_texts.json",
        "offer.txt",
    ]
    out = capsys.readouterr().out
    assert "LibreOffice n'est pas installé" in out
    assert "export-pdf" not in out
    letter = Document(folder / f"LM_{NAME}.docx")
    text = "\n".join(paragraph.text for paragraph in letter.paragraphs)
    assert "Paris, le 16 décembre 2026" in text


def test_the_letter_is_named_in_the_language_of_the_offer(tmp_path):
    cv = {"nom": "Camille Martin", "titre_cv": "Data Analyst"}
    name = "Camille_Martin_Data_Analyst"
    french = document_names(cv, tmp_path, "fr")
    assert french == (f"CV_{name}", f"LM_{name}")
    english = document_names(cv, tmp_path, "en")
    assert english == (f"CV_{name}", f"Cover_Letter_{name}")
    # Both documents share their version, whatever the one that exists.
    (tmp_path / f"Cover_Letter_{name}.pdf").write_bytes(b"pdf")
    english = document_names(cv, tmp_path, "en")
    assert english == (f"CV_{name}_v2", f"Cover_Letter_{name}_v2")


def test_a_document_is_never_replaced(folder):
    main([str(folder)])
    first = folder / f"CV_{NAME}.docx"
    first.write_bytes(b"edited by the user")
    assert main([str(folder)]) == 0
    assert first.read_bytes() == b"edited by the user"
    assert f"CV_{NAME}_v2.docx" in names(folder)
    assert f"LM_{NAME}_v2.docx" in names(folder)
    # Both documents always share their version.
    (folder / f"LM_{NAME}_v2.docx").unlink()
    main([str(folder)])
    assert f"LM_{NAME}_v3.docx" in names(folder)


def test_each_word_file_gets_its_pdf(folder, capsys, monkeypatch):
    set_pages(monkeypatch, lambda cv: 1)
    assert main([str(folder)]) == 0
    assert f"CV_{NAME}.pdf" in names(folder)
    assert f"LM_{NAME}.pdf" in names(folder)
    assert f'uv run export-pdf "{folder.as_posix()}"' in capsys.readouterr().out


def test_a_failed_pdf_keeps_the_word_files(folder, capsys, monkeypatch):
    def fail(docx, pdf, soffice) -> int:
        raise PdfError("Conversion impossible.")

    set_pages(monkeypatch, lambda cv: 1)
    monkeypatch.setattr(generate_documents, "convert_to_pdf", fail)
    assert main([str(folder)]) == 0
    assert "Conversion impossible. Enregistre-le" in capsys.readouterr().out
    assert f"CV_{NAME}.docx" in names(folder)


def test_check_writes_a_preview_and_no_document(folder, capsys):
    before = names(folder)
    assert main([str(folder), "--check"]) == 0
    assert names(folder) == before
    assert "Textes vérifiés" in capsys.readouterr().out
    preview = PREVIEW_PATH.read_text(encoding="utf-8")
    assert "40 tests dbt conçus" in preview
    assert BODY[2] in preview
    assert "None" not in preview


def test_the_contact_details_are_in_the_documents_only(folder, capsys):
    """The AI reads the preview and the messages, never the Word files (#103)."""
    details = ("camille.martin@example.com", "06 00 00 00 00")
    assert main([str(folder), "--check"]) == 0
    assert main([str(folder)]) == 0
    captured = capsys.readouterr()
    seen_by_the_ai = PREVIEW_PATH.read_text(encoding="utf-8") + captured.out
    for kind in ("CV", "LM"):
        document = Document(folder / f"{kind}_{NAME}.docx")
        text = "".join(document.element.body.itertext())
        for detail in details:
            assert detail in text
            assert detail not in seen_by_the_ai


@pytest.mark.parametrize(
    ("reviewed", "expected"),
    [
        ((True, True, True), None),
        ((False, True, True), "(profil.md)"),
        ((False, False, False), "(profil.md, experiences.md, projets.md)"),
    ],
)
def test_a_profile_not_reviewed_is_recalled_in_the_summary(
    folder, capsys, reviewed, expected
):
    keys = ("profil", "experiences", "projects")
    front = {
        key: {"reviewed": value} for key, value in zip(keys, reviewed, strict=True)
    }
    write_profile(PROFILE | {"front_matter": front})
    assert main([str(folder)]) == 0
    out = capsys.readouterr().out
    assert ("profil pas encore relu" in out) is (expected is not None)
    if expected:
        assert f"relu {expected} : vérifie chaque fait avant l'envoi." in out


def test_the_rules_file_is_created_and_announced(folder, capsys):
    main([str(folder)])
    assert LETTER_RULES_PATH.is_file()
    assert "vient d'être créé" in capsys.readouterr().out
    main([str(folder)])
    assert "vient d'être créé" not in capsys.readouterr().out


# --- One page -------------------------------------------------------------------------


def test_a_long_cv_is_shortened_and_the_user_is_told(folder, capsys, monkeypatch):
    set_pages(monkeypatch, lambda cv: 2 if cv["divers"] else 1)
    assert main([str(folder)]) == 0
    out = capsys.readouterr().out
    assert "**Retiré du CV pour tenir sur une page**" in out
    assert "- ligne « Bénévolat »" in out


@pytest.mark.parametrize("cited", [True, False])
def test_an_old_experience_leaves_the_cv_unless_the_letter_cites_it(
    folder, capsys, monkeypatch, cited
):
    profile = copy.deepcopy(PROFILE)
    profile["experiences"][0] |= {"start": "2010-01", "end": "2014-06"}
    write_profile(profile)
    # The third paragraph of BODY names the Hôtel Fictif.
    texts = copy.deepcopy(TEXTS)
    texts["letter"]["body"] = BODY if cited else BODY[:2]
    write(APPLICATION_TEXTS_PATH, texts)
    set_pages(monkeypatch, lambda cv: 2 if len(cv["experiences"]) > 1 else 1)
    assert main([str(folder)]) == 0
    out = capsys.readouterr().out
    assert ("chez Hôtel Fictif, terminée il y a plus de 10 ans" in out) is not cited
    assert ("Le CV fait 2 pages" in out) is cited


def test_a_letter_that_cites_a_removed_project_is_refused(folder, capsys, monkeypatch):
    profile, texts = copy.deepcopy(PROFILE), copy.deepcopy(TEXTS)
    profile["projects"][2] |= {"name_fr": "Projet Phare", "full_text": "Un outil"}
    texts["cv"]["projects"].append({"id": "vide", "synthesis": "Un outil."})
    texts["letter"]["body"] = [*BODY[:2], "Projet Phare répond à ce besoin."]
    write_profile(profile)
    write(APPLICATION_TEXTS_PATH, texts)
    set_pages(monkeypatch, lambda cv: 2 if len(cv["projets"]) > 2 else 1)
    assert main([str(folder)]) == 1
    assert "« Projet Phare » n'est pas sur le CV" in capsys.readouterr().err


def test_a_document_too_long_is_flagged_and_never_blocks(folder, capsys, monkeypatch):
    set_pages(monkeypatch, lambda cv: 2, lambda letter: 2)
    assert main([str(folder)]) == 0
    out = capsys.readouterr().out
    assert "Le CV fait 2 pages" in out
    assert "la lettre fait 2 pages" in out


def test_the_check_names_the_texts_to_shorten(folder, capsys, monkeypatch):
    texts = copy.deepcopy(TEXTS)
    texts["cv"]["projects"][1]["synthesis"] = "Pipeline dbt sur 500 000 ventes. " * 10
    write(APPLICATION_TEXTS_PATH, texts)
    set_pages(monkeypatch, lambda cv: 2)
    assert main([str(folder), "--check"]) == 0
    out = capsys.readouterr().out
    assert "textes à raccourcir une fois**\n\n- projects, ventes : 329" in out


def test_the_check_names_the_points_of_two_lines_once_content_is_removed(
    folder, capsys, monkeypatch
):
    profile = copy.deepcopy(PROFILE)
    long_point = "Suivi des prix " + "de chaque chambre " * 6
    profile["experiences"][0]["bullets"][0]["fr"] = long_point.strip()
    write_profile(profile)
    heading = "Points à raccourcir une fois"
    set_pages(monkeypatch, lambda cv: 1)
    assert main([str(folder), "--check"]) == 0
    assert heading not in capsys.readouterr().out
    set_pages(monkeypatch, lambda cv: 2 if cv["divers"] else 1)
    assert main([str(folder), "--check"]) == 0
    out = capsys.readouterr().out
    assert heading in out
    assert "- experiences, hotel-2019-01, « Suivi des prix de chaque" in out
    assert "122 caractères, vise 105" in out


# --- The summary ----------------------------------------------------------------------


def test_what_the_offer_asks_and_the_documents_do_not_show_is_listed(folder, capsys):
    texts = copy.deepcopy(TEXTS)
    analysis = make_analysis()
    analysis["facts"]["skills"].append(
        {"names": ["statistics"], "level": "plus", "profile_skill": "Statistiques"}
    )
    write(folder / "analysis.json", analysis)
    texts["cv"]["skills"] = [{"category": "Langages", "skills": ["SQL"]}]
    write(APPLICATION_TEXTS_PATH, texts)
    assert main([str(folder)]) == 0
    out = capsys.readouterr().out
    assert "absent de ton profil**\n\n- Snowflake (" in out
    assert "absent de tes documents**\n\n- Statistiques\n" in out


def test_every_problem_is_listed_at_once(folder, capsys):
    texts = copy.deepcopy(TEXTS)
    texts["cv"]["profile"] = "Expert Snowflake."
    texts["letter"]["body"] = ["Je connais Snowflake."]
    write(APPLICATION_TEXTS_PATH, texts)
    assert main([str(folder)]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "- CV, profile : « Snowflake »" in captured.err
    assert "- Lettre, body[1] : « Snowflake »" in captured.err


# --- What stops the command -----------------------------------------------------------


@pytest.mark.parametrize("decision", [None, {"choice": "discard"}])
def test_nothing_is_generated_before_the_decision(folder, capsys, decision):
    write(folder / "analysis.json", make_analysis() | {"decision": decision})
    assert main([str(folder)]) == 1
    assert "pas encore décidé" in capsys.readouterr().err


def test_the_texts_of_another_offer_are_refused(folder, capsys):
    write(APPLICATION_TEXTS_PATH, TEXTS | {"folder": "autre_2026-12-01"})
    assert main([str(folder)]) == 1
    assert "ne concerne pas cette offre" in capsys.readouterr().err


@pytest.mark.parametrize(
    "missing", [PROFILE_PATH, CONTACT_PATH, APPLICATION_TEXTS_PATH]
)
def test_a_missing_file_gives_a_plain_message(folder, capsys, missing):
    missing.unlink()
    assert main([str(folder)]) == 1
    assert "ntrouvable" in capsys.readouterr().err


def test_a_folder_outside_the_applications_is_refused(folder, capsys):
    assert main(["."]) == 1
    assert "Aucune analyse dans" in capsys.readouterr().err


# --- With the real LibreOffice --------------------------------------------------------


@pytest.mark.skipif(
    find_soffice() is None and not os.environ.get("CI"),
    reason="LibreOffice not installed",
)
def test_a_real_generation_gives_two_pdf_of_one_page(folder, capsys, monkeypatch):
    monkeypatch.setattr(generate_documents, "find_soffice", find_soffice)
    texts = copy.deepcopy(TEXTS)
    # Too long for one page: four long syntheses.
    profile = copy.deepcopy(PROFILE)
    sentence = "Pipeline de 500 000 ventes avec dbt. " * 12
    model = profile["projects"][0]
    profile["projects"] = [
        model | {"id": f"p{n}", "name_fr": f"Projet {n}"} for n in range(1, 11)
    ]
    texts["cv"]["projects"] = [
        {"id": f"p{n}", "synthesis": sentence} for n in range(1, 11)
    ]
    write_profile(profile)
    write(APPLICATION_TEXTS_PATH, texts)
    assert main([str(folder)]) == 0
    assert "projet « Projet 10 »" in capsys.readouterr().out
    for kind in ("CV", "LM"):
        assert len(PdfReader(folder / f"{kind}_{NAME}.pdf").pages) == 1
