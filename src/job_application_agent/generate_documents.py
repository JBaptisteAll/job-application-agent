"""Generate the CV and the cover letter of an application (issue #28).

The AI wrote its choices in `user_data/work/application_texts.json`:

    {"folder": "exemple-sa_2026-12-16", "cv": {...}, "letter": {...}}

`cv` is described in `cv_content.py`, `letter` in `letter_content.py`. This
command makes no AI call. It checks everything, makes the CV fit on one page,
then:

- with `--check`, writes nothing in the folder of the application. It lists
  what to correct, and writes the text of both documents in
  `user_data/work/preview.md` for the second reading;
- without it, writes the Word files and their PDF in the folder, with a
  summary for the user. An existing document is never replaced: a new
  generation creates `_v2`, then `_v3`.

Exit code 1 means that nothing was generated: a problem listed for the AI, or
an error for the user. The rules of the user and the notes never block.
"""

import argparse
import shutil
import sys
import tempfile
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

from job_application_agent.console import use_utf8_output
from job_application_agent.contact import restore_contact
from job_application_agent.cover_letter import FIXED_TEXTS, render_cover_letter, today
from job_application_agent.cv import render_cv
from job_application_agent.cv_content import build_cv
from job_application_agent.document_checks import (
    all_texts,
    names_skill,
    skill_names,
)
from job_application_agent.identifiers import file_part
from job_application_agent.labels import colon
from job_application_agent.language import tr, use_interface_language
from job_application_agent.letter_content import build_letter, cited_experiences
from job_application_agent.letter_rules import (
    RulesError,
    ensure_rules_file,
    read_rules,
)
from job_application_agent.offer_report import bullets, gap_text
from job_application_agent.page_fit import (
    fit_on_one_page,
    points_to_shorten,
    shorter_versions,
    texts_to_shorten,
)
from job_application_agent.paths import (
    ANALYSIS_NAME,
    APPLICATION_TEXTS_PATH,
    APPLICATIONS_FOLDER,
    CONTACT_PATH,
    COVER_LETTERS_FOLDER,
    EXPERIENCES_PATH,
    LETTER_RULES_PATH,
    OFFER_NAME,
    PREVIEW_PATH,
    PROFIL_PATH,
    PROFILE_PATH,
    PROJECTS_PATH,
    TEXTS_NAME,
)
from job_application_agent.pdf_export import PdfError, convert_to_pdf, find_soffice
from job_application_agent.write_profile import WriteError, read_json


class GenerationError(Exception):
    """Nothing can be generated: a plain message."""


@dataclass
class Documents:
    """Both documents, checked and ready to be written."""

    cv: dict[str, Any]
    letter: dict[str, Any]
    language: str
    # Removed by Python to keep the CV on one page.
    removed: list[str] = field(default_factory=list)
    # Too long for one page, whatever Python removes: for the AI, once.
    to_shorten: list[str] = field(default_factory=list)
    # Points of two lines, while Python had to remove content: for the AI, once.
    long_points: list[str] = field(default_factory=list)
    # The rules of the user that the letter does not respect.
    alerts: list[str] = field(default_factory=list)
    # What only the user can check.
    notes: list[str] = field(default_factory=list)


# --- Reading --------------------------------------------------------------------------


def read_application(folder: Path) -> tuple[dict[str, Any], str]:
    """The analysis and the offer of an application that the user decided on."""
    path = folder / ANALYSIS_NAME
    inside = folder.resolve().parent == APPLICATIONS_FOLDER.resolve()
    if not inside or not path.is_file():
        raise GenerationError(
            tr(
                f"Aucune analyse dans {folder.as_posix()}. Donne un dossier de "
                f"{APPLICATIONS_FOLDER.as_posix()}/.",
                f"No analysis in {folder.as_posix()}. Give a folder of "
                f"{APPLICATIONS_FOLDER.as_posix()}/.",
            )
        )
    analysis = read_json(path)
    decision = analysis["decision"]
    if not decision or decision["choice"] != "apply":
        raise GenerationError(
            tr(
                "Tu n'as pas encore décidé de postuler à cette offre. Lance d'abord "
                f"« uv run decide-offer {folder.as_posix()} apply ».",
                "You have not decided to apply to this offer yet. Run first "
                f'"uv run decide-offer {folder.as_posix()} apply".',
            )
        )
    offer = (folder / OFFER_NAME).read_text(encoding="utf-8")
    return analysis, offer


def read_texts(folder: Path) -> dict[str, Any]:
    """The choices of the AI. Those of another offer are refused."""
    texts = read_json(APPLICATION_TEXTS_PATH)
    if texts.get("folder") != folder.resolve().name:
        raise GenerationError(
            tr(
                f"{APPLICATION_TEXTS_PATH.as_posix()} ne concerne pas cette offre : "
                f"« folder » doit être « {folder.resolve().name} ».",
                f"{APPLICATION_TEXTS_PATH.as_posix()} is not about this offer: "
                f'"folder" must be "{folder.resolve().name}".',
            )
        )
    return texts


# --- Building -------------------------------------------------------------------------


def count_pages(render, content: dict[str, Any], language: str, soffice: str) -> int:
    """The pages of a document, from a PDF deleted at once."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as work:
        docx = render(content, Path(work) / "pages.docx", language)
        return convert_to_pdf(docx, Path(work) / "pages.pdf", soffice)


def build_documents(
    texts: dict[str, Any],
    profile: dict[str, Any],
    analysis: dict[str, Any],
    offer: str,
    soffice: str | None,
) -> Documents:
    """Check the texts, then fit the CV and measure the letter."""
    language = analysis["facts"]["language"]
    rules = read_rules()
    cv = build_cv(texts.get("cv"), profile, analysis)
    letter = build_letter(
        texts.get("letter"), cv.draft, profile, analysis, offer, rules
    )
    problems = [f"CV, {problem}" for problem in cv.problems]
    problems += [tr("Lettre, ", "Letter, ") + problem for problem in letter.problems]
    removed: list[str] = []
    to_shorten: list[str] = []
    long_points: list[str] = []
    if not problems and soffice:
        cited = cited_experiences(letter.content["corps"], cv.content["experiences"])
        versions = shorter_versions(cv.content, analysis["facts"], cited, today())
        (content, removed), pages = fit_on_one_page(
            versions,
            lambda version: count_pages(render_cv, version, language, soffice),
        )
        if pages > 1:
            cv.notes.append(
                tr(
                    f"Le CV fait {pages} pages, même raccourci au maximum. Masque une "
                    "expérience peu utile (« Visible : non » dans experiences.md), ou "
                    "raccourcis-le dans Word.",
                    f"The CV takes {pages} pages, even at its shortest. Hide a position of "
                    'little use ("Visible: no" in experiences.md), or shorten it in Word.',
                )
            )
            to_shorten = texts_to_shorten(versions[-1][0])
        if removed:
            long_points = points_to_shorten(cv.content)
            # The letter must not cite what has just left the CV.
            cv.content = content
            letter = build_letter(
                texts["letter"], content, profile, analysis, offer, rules
            )
            problems = [
                tr("Lettre, ", "Letter, ") + problem for problem in letter.problems
            ]
    if problems:
        listed = "\n".join(f"- {problem}" for problem in problems)
        raise GenerationError(
            tr(
                f"À corriger dans {APPLICATION_TEXTS_PATH.as_posix()} :\n{listed}",
                f"To correct in {APPLICATION_TEXTS_PATH.as_posix()}:\n{listed}",
            )
        )
    if soffice:
        pages = count_pages(render_cover_letter, letter.content, language, soffice)
        if pages > 1:
            letter.alerts.append(
                tr(
                    f"la lettre fait {pages} pages, une au maximum",
                    f"the letter takes {pages} pages, one at most",
                )
            )
    notes = [*cv.notes, *letter.notes]
    notes += [
        tr(
            f"Dans {LETTER_RULES_PATH.as_posix()}, {warning}.",
            f"In {LETTER_RULES_PATH.as_posix()}, {warning}.",
        )
        for warning in rules.warnings
    ]
    return Documents(
        cv=cv.content,
        letter=letter.content,
        language=language,
        removed=removed,
        to_shorten=to_shorten,
        long_points=long_points,
        alerts=letter.alerts,
        notes=notes,
    )


# --- What the offer asks and the documents do not show --------------------------------


def skills_not_shown(
    documents: Documents, profile: dict[str, Any], analysis: dict[str, Any]
) -> list[str]:
    """The skills asked that the user has, named in none of the documents."""
    facts = analysis["facts"]
    written = all_texts([documents.cv, documents.letter["corps"]])
    owned = {
        skill["profile_skill"]: skill["names"]
        for skill in facts["skills"]
        if skill["profile_skill"]
    }
    groups = skill_names(profile, facts)
    missing = []
    for skill, asked in owned.items():
        names = next((group for group in groups.values() if skill in group), [skill])
        if not any(names_skill(name, written) for name in [*names, *asked]):
            missing.append(skill)
    return missing


# --- The texts shown ------------------------------------------------------------------


def render_preview(documents: Documents) -> str:
    """Both documents as plain Markdown, for the second reading."""
    cv, letter = documents.cv, documents.letter
    fixed = FIXED_TEXTS[documents.language]
    lines = ["# CV", "", cv["nom"], "", f"**{cv['titre_cv']}**", "", cv["profil"], ""]
    lines += [
        f"- {group['categorie']}{colon()}{group['liste']}"
        for group in cv["competences"]
    ]
    for item in cv["experiences"]:
        place = f", {item['lieu']}" if item["lieu"] else ""
        lines += ["", f"## {item['intitule']}, {item['entreprise']}{place}"]
        lines += [item["dates"], "", *(f"- {point}" for point in item["points"])]
    for item in cv["projets"]:
        lines += [
            "",
            f"## {tr('Projet', 'Project')}{colon()}{item['nom']} ({item['stack']})",
        ]
        lines += ["", item["synthese"]]
    lines.append("")
    lines += [
        f"- {item['diplome']}, {item['ecole'] or ''} {item['dates']}".rstrip(" ,")
        for item in cv["formation"]
    ]
    if cv["certifications"]:
        lines.append(f"- Certifications{colon()}{cv['certifications']}")
    lines.append(f"- {cv['langues']}")
    lines += [f"- {line['libelle']}{colon()}{line['texte']}" for line in cv["divers"]]
    lines += [
        "",
        tr("# Lettre", "# Letter"),
        "",
        f"{fixed['objet_prefixe']} {letter['titre']}",
        "",
    ]
    lines += [fixed["salutation"], ""]
    for paragraph in [*letter["corps"], fixed["conclusion"], fixed["formule"]]:
        lines += [paragraph, ""]
    return "\n".join(lines)


def render_summary(
    documents: Documents,
    files: list[Path],
    profile: dict[str, Any],
    analysis: dict[str, Any],
    folder: Path,
    pdf_message: str | None,
) -> str:
    """The generation summary, shown to the user as it is."""
    lines = [
        tr(
            f"Documents créés dans {folder.as_posix()} :",
            f"Documents created in {folder.as_posix()}:",
        ),
        "",
    ]
    lines += [*(f"- {path.name}" for path in files), ""]
    if pdf_message:
        lines += [pdf_message, ""]
    lines += bullets(
        tr(
            "Retiré du CV pour tenir sur une page",
            "Removed from the CV to fit on one page",
        ),
        documents.removed,
    )
    lines += bullets(
        tr(
            "Demandé par l'offre, absent de ton profil",
            "Asked by the offer, not in your profile",
        ),
        [gap_text(gap) for gap in analysis["gaps"]],
    )
    lines += bullets(
        tr(
            "Demandé par l'offre, dans ton profil, mais absent de tes documents",
            "Asked by the offer, in your profile, but not in your documents",
        ),
        skills_not_shown(documents, profile, analysis),
    )
    lines += bullets(
        tr("Règles de la lettre non respectées", "Rules of the letter not respected"),
        documents.alerts,
    )
    lines += bullets(tr("À vérifier", "To check"), documents.notes)
    model = tr(
        f"La lettre te plaît ? Copie-la dans {COVER_LETTERS_FOLDER.as_posix()}/ : "
        "elle servira de modèle quand ton portrait de style sera refait.",
        f"Do you like the letter? Copy it to {COVER_LETTERS_FOLDER.as_posix()}/: it "
        "will be a model when your style portrait is written again.",
    )
    advice = [
        tr(
            "Relis les deux documents en entier : tu restes responsable de leur contenu.",
            "Read both documents in full: you remain responsible for their content.",
        ),
        model,
    ]
    if any(path.suffix == ".pdf" for path in files):
        advice.insert(
            1,
            tr(
                "Si tu modifies un Word, son PDF n'est plus à jour. Recrée-le avec "
                f'`uv run export-pdf "{folder.as_posix()}"`.',
                "If you change a Word file, its PDF is out of date. Create it again with "
                f'`uv run export-pdf "{folder.as_posix()}"`.',
            ),
        )
    lines += bullets(tr("Avant d'envoyer", "Before you send"), advice)
    return "\n".join(lines).rstrip()


# --- Writing --------------------------------------------------------------------------


# « Lettre de motivation » says nothing to an English-speaking recruiter (#136).
LETTER_NAMES = {"fr": "LM", "en": "Cover_Letter"}


def document_names(cv: dict[str, Any], folder: Path, language: str) -> tuple[str, str]:
    """`CV_Camille_Martin_Data_Analyst` and its letter, with a free version."""
    parts = [file_part(cv["nom"]), file_part(cv["titre_cv"])]
    base = "_".join(part for part in parts if part) or "Candidature"
    number = 1
    while True:
        suffix = "" if number == 1 else f"_v{number}"
        names = (f"CV_{base}{suffix}", f"{LETTER_NAMES[language]}_{base}{suffix}")
        taken = [folder / f"{n}{ext}" for n in names for ext in (".docx", ".pdf")]
        if not any(path.exists() for path in taken):
            return names
        number += 1


def write_documents(
    documents: Documents, folder: Path, soffice: str | None, day: date
) -> tuple[list[Path], str | None]:
    """Write the files. The Word files are kept even when a PDF fails."""
    cv_name, letter_name = document_names(documents.cv, folder, documents.language)
    words = [
        render_cv(documents.cv, folder / f"{cv_name}.docx", documents.language),
        render_cover_letter(
            documents.letter,
            folder / f"{letter_name}.docx",
            documents.language,
            letter_date=day,
        ),
    ]
    if soffice is None:
        return words, (
            tr(
                "LibreOffice n'est pas installé : vérifie que chaque document tient "
                "sur une page, puis enregistre-le en PDF depuis Word.",
                "LibreOffice is not installed: check that each document fits on one "
                "page, then save it as a PDF from Word.",
            )
        )
    files = []
    message = None
    for word in words:
        files.append(word)
        try:
            convert_to_pdf(word, word.with_suffix(".pdf"), soffice)
            files.append(word.with_suffix(".pdf"))
        except PdfError as error:
            advice = tr(
                "Enregistre-le en PDF depuis Word.", "Save it as a PDF from Word."
            )
            message = f"{error} {advice}"
    return files, message


def review_note(profile: dict[str, Any]) -> list[str]:
    """The reminder that the profile files are not reviewed yet (#107)."""
    files = {
        "profil": PROFIL_PATH,
        "experiences": EXPERIENCES_PATH,
        "projects": PROJECTS_PATH,
    }
    unreviewed = [
        files[key].name
        for key, front_matter in profile.get("front_matter", {}).items()
        if not front_matter["reviewed"]
    ]
    if not unreviewed:
        return []
    listed = ", ".join(unreviewed)
    return [
        tr(
            f"Ces documents viennent d'un profil pas encore relu ({listed}) : vérifie "
            "chaque fait avant l'envoi.",
            f"These documents come from a profile not reviewed yet ({listed}): check "
            "each fact before you send them.",
        )
    ]


def generate(folder: Path, check: bool, day: date) -> str:
    """Run the command and return the text to show."""
    for path in (PROFILE_PATH, CONTACT_PATH):
        if not path.is_file():
            raise GenerationError(
                tr(
                    f"{path.as_posix()} introuvable : lance d'abord "
                    "« uv run read-profile ».",
                    f'{path.as_posix()} not found: run "uv run read-profile" first.',
                )
            )
    analysis, offer = read_application(folder)
    # The phone and the email are added here, once the AI has done its part.
    profile = restore_contact(read_json(PROFILE_PATH), read_json(CONTACT_PATH))
    texts = read_texts(folder)
    created = ensure_rules_file()
    soffice = find_soffice()
    documents = build_documents(texts, profile, analysis, offer, soffice)
    if created:
        documents.notes.append(
            tr(
                f"{LETTER_RULES_PATH.as_posix()} vient d'être créé : il contient les "
                "règles d'écriture de tes lettres, que tu peux modifier.",
                f"{LETTER_RULES_PATH.as_posix()} was just created: it holds the writing "
                "rules of your letters, which you can change.",
            )
        )
    documents.notes += review_note(profile)
    if check:
        PREVIEW_PATH.write_text(render_preview(documents), encoding="utf-8")
        lines = [
            tr(
                f"Textes vérifiés. Aperçu : {PREVIEW_PATH.as_posix()}",
                f"Texts checked. Preview: {PREVIEW_PATH.as_posix()}",
            ),
            "",
        ]
        lines += bullets(
            tr(
                "Retiré du CV pour tenir sur une page",
                "Removed from the CV to fit on one page",
            ),
            documents.removed,
        )
        lines += bullets(
            tr(
                "CV trop long, textes à raccourcir une fois",
                "CV too long, texts to shorten once",
            ),
            documents.to_shorten,
        )
        lines += bullets(
            tr(
                "Points à raccourcir une fois, pour garder plus de contenu",
                "Points to shorten once, to keep more content",
            ),
            documents.long_points,
        )
        lines += bullets(
            tr("Règles de la lettre à corriger", "Rules of the letter to correct"),
            documents.alerts,
        )
        return "\n".join(lines).rstrip()
    files, pdf_message = write_documents(documents, folder, soffice, day)
    # Kept with the documents: a later change starts from these texts.
    shutil.copyfile(APPLICATION_TEXTS_PATH, folder / TEXTS_NAME)
    return render_summary(documents, files, profile, analysis, folder, pdf_message)


def main(argv: list[str] | None = None) -> int:
    """Run `generate-documents` and return its exit code (0 or 1)."""
    use_utf8_output()
    use_interface_language()
    parser = argparse.ArgumentParser(
        prog="generate-documents",
        description=tr(
            "Crée le CV et la lettre d'une candidature, sans rien envoyer.",
            "Creates the CV and the letter of an application, without sending anything.",
        ),
    )
    parser.add_argument(
        "folder",
        type=Path,
        help=tr("dossier de la candidature", "folder of the application"),
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help=tr(
            "vérifie les textes et écrit un aperçu, sans créer de document",
            "checks the texts and writes a preview, without creating any document",
        ),
    )
    args = parser.parse_args(argv)
    try:
        print(generate(args.folder, args.check, today()))
    except (GenerationError, PdfError, RulesError, WriteError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
