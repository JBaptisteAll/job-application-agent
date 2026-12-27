"""The whole flow, from the LinkedIn export to the CV and the letter (issue #33).

Every command runs in the order of the `/init-profil` and `/candidature` skills,
for Camille Exemple, an invented person, and the fictional offer of Exemple Santé.
No AI is called: what it would write is in `tests/fixtures/camille/`.

- `evaluation/linkedin_export.toml` holds the traps of a real export;
- its KUMQUAT words mark what the agent must never take: none may reach a file.

The PDF files are checked when LibreOffice is installed, as in the CI.
"""

import contextlib
import io
import json
import shutil
from dataclasses import dataclass
from pathlib import Path

import pytest
from docx import Document
from pypdf import PdfReader

from job_application_agent import (
    fictional_archive,
    generate_documents,
    init_profile,
    letter_rules,
    offer_analysis,
    onboarding_answers,
    read_profile,
    readiness,
    style_sources,
    text_checks,
    write_profile,
)
from job_application_agent.offer_facts import check_offer_facts
from job_application_agent.paths import (
    AI_TEXTS_PATH,
    ANSWERS_PATH,
    APPLICATION_TEXTS_PATH,
    APPLICATIONS_FOLDER,
    ARCHIVE_CONTACT_PATH,
    CONTACT_PATH,
    EXPERIENCES_PATH,
    OFFER_FACTS_PATH,
    OFFER_PATH,
    PROFIL_PATH,
    PROFILE_PATH,
    WORK,
)
from job_application_agent.pdf_export import find_soffice
from job_application_agent.personal_data import (
    WITNESS,
    Value,
    created_files,
    file_text,
    search,
)

ROOT = Path(__file__).parents[1]
TEXTS = ROOT / "tests" / "fixtures" / "camille"
OFFER = ROOT / "evaluation" / "offers" / "data-analyst" / "offer.txt"
PHONE = "+33 6 39 98 00 01"
EMAIL = "camille.exemple@example.com"
PLACEHOLDERS = ["[À COMPLÉTER]", "[CHIFFRE ?]", "[NE PAS AFFICHER]", "{{", "{%"]

needs_soffice = pytest.mark.skipif(
    find_soffice() is None, reason="needs LibreOffice, installed in the CI"
)


@dataclass
class Flow:
    """What the whole flow created."""

    root: Path
    folder: Path
    # The text printed by each command, which the AI also reads.
    shown: dict[str, str]

    def created(self) -> list[Path]:
        """Every file that the commands wrote in `user_data/`."""
        return created_files(self.root)

    def text(self, pattern: str) -> str:
        (path,) = self.folder.glob(pattern)
        return file_text(path)


@pytest.fixture(scope="module")
def flow(tmp_path_factory):
    """Run every command once, from a folder like a fresh clone."""
    root = tmp_path_factory.mktemp("clone")
    shown: dict[str, str] = {}

    def run(name, main, *arguments):
        output, errors = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
            code = main(list(arguments))
        assert code == 0, f"{name}: {output.getvalue()}{errors.getvalue()}"
        shown[name] = output.getvalue()

    with pytest.MonkeyPatch.context() as patch:
        patch.chdir(root)
        source = fictional_archive.SOURCE_PATH
        source.parent.mkdir()
        shutil.copy(ROOT / source, source)

        # /init-profil
        run("fictional-archive", fictional_archive.main)
        run("init-profil", init_profile.main)
        shutil.copy(TEXTS / "onboarding_answers.json", ANSWERS_PATH)
        run("check-answers", onboarding_answers.main)
        run("style-sources", style_sources.main)
        shutil.copy(TEXTS / "ai_texts.json", AI_TEXTS_PATH)
        run("check-texts", text_checks.main)
        run("write-profile", write_profile.main)
        run("check-ready", readiness.main)

        # /candidature
        run("read-profile", read_profile.main, "--new-application")
        shutil.copy(OFFER, OFFER_PATH)
        shutil.copy(TEXTS / "offer_facts.json", OFFER_FACTS_PATH)
        run("analyse-offer", offer_analysis.main)
        (folder,) = APPLICATIONS_FOLDER.iterdir()
        run("decide-offer", offer_analysis.main_decide, folder.as_posix(), "apply")
        run("letter-guide", letter_rules.main, "fr")
        texts = json.loads((TEXTS / "application_texts.json").read_text("utf-8"))
        texts["folder"] = folder.name
        APPLICATION_TEXTS_PATH.write_text(json.dumps(texts), encoding="utf-8")
        generate = generate_documents.main
        run("generate-documents --check", generate, folder.as_posix(), "--check")
        run("generate-documents", generate, folder.as_posix())

        # /candidature <folder>, after another offer
        run("clear", read_profile.main, "--new-application")
        run("resume", read_profile.main, "--resume", folder.as_posix())
        run("resume --check", generate, folder.as_posix(), "--check")

        yield Flow(root, root / folder, shown)


# --- The result -------------------------------------------------------------


def test_the_flow_creates_the_word_files(flow):
    assert flow.folder.name.startswith("exemple-sante_")
    assert {path.name for path in flow.folder.glob("*.docx")} == {
        "CV_Camille_Exemple_Data_Analyst.docx",
        "LM_Camille_Exemple_Data_Analyst.docx",
    }


def test_the_full_analysis_is_ready_to_read(flow):
    text = (flow.folder / "analyse.md").read_text(encoding="utf-8")
    assert "\n## Ta décision\n\n**Postuler**" in text
    assert "\n## À préparer avant l'entretien\n" in text
    assert "/analyse.md" in flow.shown["analyse-offer"]


def test_the_cv_uses_the_usual_language_levels(flow):
    text = flow.text("CV_*.docx")
    assert "Français (Langue maternelle), Anglais (Courant)" in text


@needs_soffice
@pytest.mark.parametrize("document", ["CV", "LM"])
def test_each_pdf_is_one_page_with_the_contact_details(flow, document):
    (path,) = flow.folder.glob(f"{document}_*.pdf")
    assert len(PdfReader(path).pages) == 1
    assert PdfReader(path).metadata.author == "Camille Exemple"
    assert PHONE in file_text(path)
    assert EMAIL in file_text(path)


@pytest.mark.parametrize("document", ["CV_*.docx", "LM_*.docx"])
def test_no_placeholder_in_a_document(flow, document):
    text = flow.text(document)
    assert [mark for mark in PLACEHOLDERS if mark in text] == []


def test_an_application_starts_again_from_its_last_version(flow):
    assert "Textes : dernière version des documents" in flow.shown["resume"]
    assert "Textes vérifiés" in flow.shown["resume --check"]
    # The facts put back are still valid: the user may correct one of them.
    work = flow.root / WORK
    facts = json.loads((work / OFFER_FACTS_PATH.name).read_text(encoding="utf-8"))
    profile = json.loads((flow.root / PROFILE_PATH).read_text(encoding="utf-8"))
    offer = (work / OFFER_PATH.name).read_text(encoding="utf-8")
    assert check_offer_facts(facts, profile, offer) == []


# --- Private data -----------------------------------------------------------


def test_the_witness_word_is_in_no_created_file(flow):
    assert {".docx", ".json", ".md", ".txt"} <= {path.suffix for path in flow.created()}
    result = search([Value("mot témoin", WITNESS)], flow.root)
    assert result.found == {}
    assert result.unread == {}


def test_the_witness_word_is_in_no_message(flow):
    leaks = [name for name, text in flow.shown.items() if WITNESS in text.upper()]
    assert leaks == []


def test_the_phone_and_the_email_stay_out_of_what_the_ai_reads(flow):
    apart = {ARCHIVE_CONTACT_PATH, CONTACT_PATH}
    for path in (flow.root / WORK).rglob("*"):
        if path.is_file() and path.relative_to(flow.root) not in apart:
            text = path.read_text(encoding="utf-8")
            assert EMAIL not in text, path.name
            assert "39 98" not in text, path.name
    for name, text in flow.shown.items():
        assert EMAIL not in text, name
        assert "39 98" not in text, name


# --- The traps of the export ------------------------------------------------


def test_the_same_phone_is_shown_once(flow):
    cv = flow.text("CV_*.docx")
    assert cv.count(PHONE) == 1
    assert "0639980001" not in cv


def test_the_missing_start_date_is_left_to_the_user(flow):
    profil = (flow.root / PROFIL_PATH).read_text(encoding="utf-8")
    assert "- Début : [À COMPLÉTER]" in profil


def test_a_position_without_description_gets_no_invented_point(flow):
    profile = json.loads((flow.root / PROFILE_PATH).read_text(encoding="utf-8"))
    bullets = {item["id"]: len(item["bullets"]) for item in profile["experiences"]}
    assert bullets["exemple-logistique-2022-09"] == 0
    assert "Exemple Logistique" in flow.text("CV_*.docx")
    assert (
        "Expérience « exemple-logistique-2022-09 » affichée sans point"
        in flow.shown["generate-documents"]
    )
    experiences = (flow.root / EXPERIENCES_PATH).read_text(encoding="utf-8")
    assert "- [À COMPLÉTER]" in experiences


def test_a_position_without_description_keeps_its_title_and_location(flow):
    experiences = (flow.root / EXPERIENCES_PATH).read_text(encoding="utf-8")
    assert "- Poste (EN) : Data Assistant" in experiences
    assert "- Lieu (EN) : [À COMPLÉTER]" not in experiences
    # The CV shows the city and the country, never the region of LinkedIn.
    assert "Auvergne" not in flow.text("CV_*.docx")


def test_a_skill_named_twice_is_shown_once(flow):
    assert "langage de programmation" not in flow.text("CV_*.docx")


def test_a_tool_found_in_a_project_joins_the_skills(flow):
    profile = json.loads((flow.root / PROFILE_PATH).read_text(encoding="utf-8"))
    assert "Looker Studio" in [skill["skill_fr"] for skill in profile["skills"]]
    assert "Looker Studio" in flow.text("CV_*.docx")


def test_the_titles_have_no_emoji_and_no_entity(flow):
    cv = flow.text("CV_*.docx")
    assert "Suivi des ventes" in cv
    assert "📊" not in cv
    assert "amp;amp;" not in cv


# --- The offer --------------------------------------------------------------


def test_the_missing_skill_is_only_in_the_summary(flow):
    assert "orchestration" in flow.shown["generate-documents"]
    for document in ("CV_*.docx", "LM_*.docx"):
        assert "orchestration" not in flow.text(document).lower()


def test_the_user_is_not_asked_about_what_they_already_decided(flow):
    # The letter names CI/CD, linked to GitHub Actions by the analysis, and the
    # user chose to hide the GitHub link during the onboarding.
    assert "CI/CD" in flow.text("LM_*.docx")
    summary = flow.shown["generate-documents"]
    assert "« CI »" not in summary
    assert "« CD »" not in summary
    assert "Lien absent" not in summary


def test_the_link_accepted_is_on_the_cv_and_the_hidden_one_is_not(flow):
    (path,) = flow.folder.glob("CV_*.docx")
    links = {
        relation.target_ref
        for relation in Document(path).part.rels.values()
        if relation.is_external
    }
    # Neither the GitHub link, which the user chose to hide, nor any other one.
    assert links == {
        "https://www.linkedin.com/in/camille-exemple-fictive",
        "https://example.com/camille",
        f"mailto:{EMAIL}",
    }


def test_the_user_is_told_that_the_profile_is_not_reviewed(flow):
    assert "Profil pas encore relu" in flow.shown["read-profile"]
    assert "profil pas encore relu" in flow.shown["generate-documents"]
