"""The `/candidature` commands in English, for the fictional profile (issue #55).

The same offer, once with the French interface and once with the English one: the
score and the documents must be the same, and every message must be in English.
No AI is called.
"""

import json
import re
import shutil
from pathlib import Path

import pytest
from test_english_onboarding import FRENCH, onboarding, run

from job_application_agent import (
    generate_documents,
    letter_rules,
    offer_analysis,
    read_profile,
    readiness,
)
from job_application_agent.language import in_language, set_language
from job_application_agent.letter_rules import DEFAULT_RULES_PATHS, parse_rules
from job_application_agent.offer_report import NOTES_TITLE
from job_application_agent.paths import (
    APPLICATION_TEXTS_PATH,
    APPLICATIONS_FOLDER,
    LETTER_RULES_PATH,
    OFFER_FACTS_PATH,
    OFFER_PATH,
)
from job_application_agent.personal_data import file_text

ROOT = Path(__file__).parents[1]
TEXTS = ROOT / "tests" / "fixtures" / "camille"
OFFER = ROOT / "evaluation" / "offers" / "data-analyst" / "offer.txt"
SKILLS = ROOT / ".claude" / "skills"
SKILL = "".join(
    (SKILLS / "candidature" / name).read_text(encoding="utf-8")
    for name in ("SKILL.md", "documents.md")
)


def fake_pdf(docx: Path, pdf: Path, soffice: str) -> int:
    """No LibreOffice: only the messages and the Word files are compared here."""
    pdf.write_bytes(b"pdf")
    return 1


def application(
    language: str, patch: pytest.MonkeyPatch
) -> tuple[Path, dict[str, str]]:
    """Every command of the skill, in order, with what each one shows."""
    onboarding(Path(), language)
    set_language("fr")
    patch.setattr(generate_documents, "find_soffice", lambda: "soffice")
    patch.setattr(generate_documents, "count_pages", lambda *_: 1)
    patch.setattr(generate_documents, "convert_to_pdf", fake_pdf)
    shown = {}

    def step(name: str, main, *arguments: str) -> None:
        code, shown[name] = run(main, *arguments)
        assert code == 0, f"{name}: {shown[name]}"

    step("check-ready", readiness.main)
    step("read-profile", read_profile.main, "--new-application")
    shutil.copy(OFFER, OFFER_PATH)
    shutil.copy(TEXTS / "offer_facts.json", OFFER_FACTS_PATH)
    step("analyse-offer", offer_analysis.main)
    (folder,) = APPLICATIONS_FOLDER.iterdir()
    step("decide-offer", offer_analysis.main_decide, folder.as_posix(), "apply")
    step("letter-guide", letter_rules.main, "fr")
    texts = json.loads((TEXTS / "application_texts.json").read_text("utf-8"))
    texts["folder"] = folder.name
    APPLICATION_TEXTS_PATH.write_text(json.dumps(texts), encoding="utf-8")
    generate = generate_documents.main
    step("generate-documents --check", generate, folder.as_posix(), "--check")
    step("generate-documents", generate, folder.as_posix())
    step("resume", read_profile.main, "--resume", folder.as_posix())
    return folder.resolve(), shown


@pytest.fixture(scope="module")
def both(tmp_path_factory):
    results = {}
    for language in ("fr", "en"):
        with pytest.MonkeyPatch.context() as patch:
            patch.chdir(tmp_path_factory.mktemp(language))
            results[language] = application(language, patch)
            results[language] += (LETTER_RULES_PATH.read_text(encoding="utf-8"),)
    return results


def analysis_of(folder: Path) -> dict:
    return json.loads((folder / "analysis.json").read_text(encoding="utf-8"))


def test_the_score_is_the_same_in_both_languages(both):
    scores = {}
    for language, (folder, *_) in both.items():
        score = analysis_of(folder)["score"]
        points = [
            (item["key"], item["points"], item["maximum"], item["malus"])
            for item in score["components"]
        ]
        scores[language] = (score["total"], points, score["unproven"])
    assert scores["fr"] == scores["en"]
    assert scores["fr"][0] is not None


@pytest.mark.parametrize("document", ["CV_*.docx", "LM_*.docx"])
def test_the_documents_follow_the_offer_and_not_the_interface(both, document):
    texts = []
    for folder, *_ in both.values():
        (path,) = folder.glob(document)
        # The date of the file is in its properties.
        texts.append(re.sub(r"\d{4}-\d\d-\d\dT[\d:]+Z", "", file_text(path)))
    assert texts[0] == texts[1]


def own_words(folder: Path) -> list[str]:
    """What is not a message: the offer, the profile, and what the AI wrote."""
    words: list[str] = []

    def collect(value) -> None:
        if isinstance(value, str):
            words.append(value)
        elif isinstance(value, dict | list):
            for item in value.values() if isinstance(value, dict) else value:
                collect(item)

    collect(analysis_of(folder)["facts"])
    collect(json.loads(Path(folder / "application_texts.json").read_text("utf-8")))
    profile = folder.parents[1] / "work" / "profile.json"
    collect(json.loads(profile.read_text(encoding="utf-8")))
    return sorted({" ".join(word.split()) for word in words}, key=len, reverse=True)


def test_the_commands_only_speak_english(both):
    folder, shown, *_ = both["en"]
    words = [word for word in own_words(folder) if len(word) > 3]
    report = (folder / "analyse.md").read_text(encoding="utf-8")
    for name, text in {**shown, "analyse.md": report}.items():
        if name == "letter-guide":
            # The portrait is the one of the French fixture, and the expressions
            # forbidden in a French letter are French: only the titles and the
            # length are messages.
            titles = "\n".join(re.findall(r"^## .*$", text, re.MULTILINE))
            text = titles + text.split("## Length")[1].split("## Style")[0]
        text = " ".join(text.split())
        for word in words:
            text = text.replace(word, "")
        found = FRENCH.search(text)
        assert not found, (name, text[max(found.start() - 60, 0) : found.end() + 60])


def test_the_report_is_written_in_english(both):
    folder, *_ = both["en"]
    report = (folder / "analyse.md").read_text(encoding="utf-8")
    assert "\n## Your decision\n\n**Apply**, on " in report
    assert "\n## To prepare before the interview\n" in report
    assert f"\n{NOTES_TITLE.en}\n" in report
    assert analysis_of(folder)["interface_language"] == "en"


def test_the_user_gets_the_rules_of_the_letter_in_their_language(both):
    assert both["fr"][2].startswith("# Règles de la lettre de motivation\n")
    assert both["en"][2].startswith("# Cover letter rules\n")


def test_both_files_of_rules_ask_for_the_same_things():
    french, english = (
        parse_rules(path.read_text(encoding="utf-8"))
        for path in DEFAULT_RULES_PATHS.values()
    )
    assert french.warnings == english.warnings == []
    assert french.forbidden == english.forbidden
    assert french.openers == english.openers
    assert french.settings == english.settings
    assert len(french.style) == len(english.style)
    assert len(french.structure) == len(english.structure)


def test_the_default_structure_is_never_taken_for_an_edited_one():
    rules = parse_rules(DEFAULT_RULES_PATHS["en"].read_text(encoding="utf-8"))
    assert not letter_rules.is_edited(rules.structure)
    portrait = (
        "- **Structure of a letter**: starts with a fact.\n- **To avoid**: jokes."
    )
    assert letter_rules.letter_structure(rules, portrait) == ["starts with a fact."]


def test_a_report_keeps_its_language_when_the_interface_changes(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    folder, _ = application("fr", monkeypatch)
    path = folder / "analyse.md"
    path.write_text(
        path.read_text(encoding="utf-8").split(NOTES_TITLE.fr)[0]
        + f"{NOTES_TITLE.fr}\n\nVoir Alex.\n",
        encoding="utf-8",
    )
    with in_language("en"):
        offer_analysis.decide(folder, "discard", "skills", offer_analysis.today_here())
    report = path.read_text(encoding="utf-8")
    assert "**Écarter** (compétences), le " in report
    assert "Voir Alex." in report
    assert "Your decision" not in report
    assert not (folder / "analyse_v2.md").exists()


# --- The skill ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("french", "english"),
    [
        ("Écarté de tes CV", "Left out of your CVs"),
        ("À vérifier dans tes fichiers", "To check in your files"),
        ("Brouillon de la candidature précédente gardé", "Draft of the former"),
        ("Aucune analyse dans", "No analysis in"),
        ("Candidature reprise", "Application resumed"),
        ("Textes : aucun", "Texts: none"),
        ("Textes : brouillon", "Texts: draft"),
        ("Textes : dernière version", "Texts: last version"),
        ("Offre lue, seule", "Offer read, alone"),
        ("Page entière lue, à trier", "Whole page read, to sort out"),
        ("Message caché destiné aux IA", "Hidden message for AIs"),
        ("Faits à corriger", "Facts to correct"),
        ("déjà analysée", "already analyzed"),
        ("Analyse arrêtée", "Analysis stopped"),
        ("Fichier créé", "File created"),
        ("À corriger", "To correct"),
        ("CV trop long, textes à raccourcir", "CV too long, texts to shorten"),
        ("Points à raccourcir", "Points to shorten"),
        ("Règles de la lettre à corriger", "Rules of the letter to correct"),
        ("Retiré du CV", "Removed from the CV"),
        ("fichier introuvable", "file not found"),
    ],
)
def test_the_skill_knows_the_messages_in_both_languages(french, english):
    code = "".join(
        path.read_text(encoding="utf-8")
        for path in (ROOT / "src/job_application_agent").glob("*.py")
    )
    # A long text is cut in several lines in the code.
    code = re.sub(r'"\s*\n\s*f?"', "", code)
    for text in (french, english):
        assert text in SKILL
        assert text in code
