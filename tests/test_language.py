"""The interface language, the marks and the labels in both languages (#55)."""

import ast
import json
import re
from pathlib import Path

import pytest

from job_application_agent import entries_reader, labels, profile_reader
from job_application_agent.labels import CHOICES, LABELS, choice_value, label, label_key
from job_application_agent.language import (
    Text,
    current_language,
    interface_language,
    set_language,
    tr,
)
from job_application_agent.markers import (
    HIDDEN,
    MISSING_FIGURE,
    TO_COMPLETE,
    has_placeholder,
    is_empty,
    is_hidden,
)

SRC = Path(__file__).parents[1] / "src" / "job_application_agent"

# --- The language of a command ------------------------------------------------


def test_a_text_follows_the_interface_language():
    text = Text("Bonjour", "Hello")
    assert (tr("oui", "yes"), str(text)) == ("oui", "Bonjour")
    set_language("en")
    assert (tr("oui", "yes"), str(text)) == ("yes", "Hello")


def test_an_unknown_language_gives_french():
    set_language("de")
    assert current_language() == "fr"


def write(root: Path, name: str, text: str) -> None:
    path = root / "user_data" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def test_the_language_is_french_without_any_file(tmp_path):
    assert interface_language(tmp_path) == "fr"


def test_the_language_comes_from_the_questions_before_the_profile_exists(tmp_path):
    write(tmp_path, "work/questions.json", json.dumps({"interface_language": "en"}))
    assert interface_language(tmp_path) == "en"


def test_the_language_of_the_profile_comes_first(tmp_path):
    write(tmp_path, "work/questions.json", json.dumps({"interface_language": "en"}))
    write(tmp_path, "profil.md", "---\ninterface_language: fr\n---\n")
    assert interface_language(tmp_path) == "fr"
    write(tmp_path, "profil.md", '\ufeff---\ninterface_language: "EN"\n---\n')
    assert interface_language(tmp_path) == "en"


@pytest.mark.parametrize("questions", ["", "{", "[]", '{"interface_language": 3}'])
def test_a_broken_file_never_stops_a_command(tmp_path, questions):
    write(tmp_path, "work/questions.json", questions)
    assert interface_language(tmp_path) == "fr"


# --- The marks ----------------------------------------------------------------


@pytest.mark.parametrize(
    "value",
    [
        "[INCOMPLETE]",
        "[incomplete]",
        "INCOMPLETE",
        "[INCOMPLET]",
        "[À COMPLÉTER]",
        "a completer",
        "[INVISIBLE]",
        "INVISIBLE",
        "`[INVISIBLE]`",
        "[NE PAS AFFICHER]",
        "ne pas afficher",
        "[XX ?]",
        "[XX]",
        "[CHIFFRE ?]",
        "N/A",
        "n/a",
        "aucun",
        "None",
        "",
    ],
)
def test_a_value_that_says_nothing_is_empty(value):
    assert is_empty(value)


@pytest.mark.parametrize("value", ["Invisible", "Incomplete", "Aucune idée", "XXL"])
def test_a_real_name_is_never_taken_for_a_mark(value):
    assert not is_empty(value)
    assert not is_hidden(value)


@pytest.mark.parametrize(
    ("text", "mark"),
    [
        ("Réduit de [XX ?] heures", MISSING_FIGURE),
        ("Réduit de [XX?] heures", MISSING_FIGURE),
        ("Réduit de [XX %] le délai", MISSING_FIGURE),
        ("Réduit de [ xx ] heures", MISSING_FIGURE),
        ("Réduit de [CHIFFRE?] heures", MISSING_FIGURE),
        ("Voir [NE PAS AFFICHER] ici", HIDDEN),
        ("Voir [invisible] ici", HIDDEN),
        ("[a completer] plus tard", TO_COMPLETE),
    ],
)
def test_a_mark_is_found_in_a_text_whatever_its_form(text, mark):
    assert has_placeholder(text, [mark])


def test_a_word_in_brackets_is_not_a_mark():
    assert not has_placeholder("Un [XXL] et un tableau [incomplets]")


# --- The labels ---------------------------------------------------------------


@pytest.mark.parametrize("language", ["fr", "en"])
def test_a_label_is_read_in_both_languages(language):
    set_language(language)
    for key in LABELS:
        assert label_key(label(key), [key]) == key


KEYS_READ_TOGETHER = {
    "sections": profile_reader.SECTIONS,
    "identity": profile_reader.IDENTITY_FIELDS,
    "search": [*profile_reader.SEARCH_FIELDS, "search_zones"],
    "positioning": profile_reader.POSITIONING_BLOCKS,
    "education": profile_reader.EDUCATION_FIELDS,
    "volunteering": profile_reader.VOLUNTEERING_FIELDS,
    "zones": profile_reader.ZONE_COLUMNS,
    **{key: columns for key, (columns, _) in profile_reader.TABLES.items()},
    "experience": [
        *entries_reader.EXPERIENCE_FIELDS,
        *entries_reader.EXPERIENCE_BLOCKS,
        "show",
        "do_not_cite",
    ],
    "project": [
        *entries_reader.PROJECT_FIELDS,
        *entries_reader.PROJECT_BLOCKS,
        "show",
        "do_not_cite",
    ],
}


@pytest.mark.parametrize("place", KEYS_READ_TOGETHER)
def test_two_fields_of_one_place_never_share_a_label(place):
    keys = KEYS_READ_TOGETHER[place]
    forms = [form for key in keys for form in labels.LABEL_FORMS[key]]
    assert len(forms) == len(set(forms))


def test_a_choice_is_read_in_both_languages():
    assert choice_value("remote", "On-site.") == "sur site"
    assert choice_value("remote", "HYBRID") == "hybride"
    assert choice_value("contract_types", "cdi") == "CDI"
    assert choice_value("contract_types", "permanent") == "CDI"
    assert choice_value("remote", "parfois") is None
    for key, choices in CHOICES.items():
        for french, english in choices.items():
            assert choice_value(key, french) == choice_value(key, english) == french


# --- No text in one language only ---------------------------------------------

# The modules whose texts exist in both languages. The other ones follow (#55).
TRANSLATED = [
    "contact.py",
    "profile_update.py",
    "update_profile.py",
    "cv_content.py",
    "document_checks.py",
    "generate_documents.py",
    "letter_content.py",
    "letter_rules.py",
    "offer_analysis.py",
    "offer_facts.py",
    "offer_page.py",
    "offer_proofs.py",
    "offer_report.py",
    "page_fit.py",
    "pdf_export.py",
    "read_profile.py",
    "readiness.py",
    "scoring.py",
    "work_files.py",
    "entries_reader.py",
    "entries_writer.py",
    "fact_checks.py",
    "found_skills.py",
    "init_profile.py",
    "language_switch.py",
    "onboarding_answers.py",
    "onboarding_questions.py",
    "profile_reader.py",
    "profile_writer.py",
    "style_sources.py",
    "text_checks.py",
    "write_profile.py",
]
FRENCH = re.compile(
    r"[éèêàçùôîÀÉ«]|\b(le|la|les|des|du|une|dans|pour|avec|sur|est|sont|ton|tes|pas)\b"
)
# French words that the code compares or saves: they are never shown as they are.
VALUES = {
    "Afficher",
    "À ne pas citer",
    "ne pas afficher",
    # The words of a CV, in French and in English side by side.
    "Intermédiaire",
    "Avancé",
    # The answer to question 11, saved with its French word.
    "les deux",
    "indifférent",
    "centre d'intérêt",
    # The fixed words of a CV, which follow the language of the offer.
    "présent",
    "Bénévolat",
    "Centres d'intérêt",
    "Français",
    "Néerlandais",
    "Hébreu",
    "Coréen",
    "français",
    # A word of the offer, and the signs around a quote.
    "Télétravail complet",
    "une",
    "(?:ans?|années?|years?|yrs?)",
    ' "«».…',
    '«" ',
}


def untranslated(source: str) -> list[str]:
    """The French texts of a module that are not next to their English version."""
    tree = ast.parse(source)
    allowed: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and getattr(node.func, "id", "") in (
            "tr",
            "Text",
        ):
            allowed |= {id(child) for child in ast.walk(node)}
        body = getattr(node, "body", None)
        if isinstance(body, list) and body and isinstance(body[0], ast.Expr):
            allowed.add(id(body[0].value))
        if isinstance(node, ast.Call) and getattr(node.func, "attr", "") == "compile":
            allowed |= {id(child) for child in ast.walk(node)}
    return [
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and id(node) not in allowed
        and FRENCH.search(node.value)
        and node.value not in VALUES
    ]


@pytest.mark.parametrize("module", TRANSLATED)
def test_every_text_exists_in_both_languages(module):
    assert untranslated((SRC / module).read_text(encoding="utf-8")) == []


def test_a_text_in_french_only_is_found():
    assert untranslated('print("Fichier créé")') == ["Fichier créé"]
    assert untranslated('print(tr("Fichier créé", "File created"))') == []


def english_versions(source: str) -> list[str]:
    """The second argument of every `tr` and `Text`."""
    found = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Call) and getattr(node.func, "id", "") in (
            "tr",
            "Text",
        ):
            parts = [
                child.value
                for child in ast.walk(node.args[1])
                if isinstance(child, ast.Constant) and isinstance(child.value, str)
            ]
            found.append(" ".join(parts))
    return found


# Names shown in French on purpose, in an English text.
NAMES = ["Île-de-France", "alternance", "stage"]


@pytest.mark.parametrize("module", [*TRANSLATED, "labels.py"])
def test_no_french_is_left_in_an_english_text(module):
    source = (SRC / module).read_text(encoding="utf-8")
    left = []
    for text in english_versions(source):
        for name in NAMES:
            text = text.replace(name, "")
        if FRENCH.search(text):
            left.append(text)
    assert left == []
