"""Tests for the cover letter rules of the user (issue #28). All fictional."""

import json

import pytest

from job_application_agent.letter_rules import (
    DEFAULT_RULES_PATHS,
    RulesError,
    check_rules,
    default_structure,
    ensure_rules_file,
    letter_structure,
    main,
    parse_rules,
    read_rules,
)
from job_application_agent.paths import LETTER_RULES_PATH, PROFILE_PATH, WORK

DEFAULT_TEXT = DEFAULT_RULES_PATHS["fr"].read_text(encoding="utf-8")
DEFAULT = parse_rules(DEFAULT_TEXT)
CONCLUSION = "Je serais disponible pour un échange à votre convenance."
NAMES = ["Exemple SA", "Data Analyst"]
PORTRAIT = (
    "- **Ton et registre** : direct.\n"
    "- **Structure d'une lettre** : une accroche, puis deux preuves.\n"
    "- **À éviter** : les superlatifs."
)


def alerts(*body: str, language: str = "fr", rules=DEFAULT, names=NAMES) -> list[str]:
    return check_rules(list(body), CONCLUSION, language, rules, names)


# --- The file -------------------------------------------------------------------------


def test_the_file_is_created_once_and_never_changed(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert ensure_rules_file() is True
    assert LETTER_RULES_PATH.read_bytes() == DEFAULT_RULES_PATHS["fr"].read_bytes()
    LETTER_RULES_PATH.write_text("## 4. Moi\n- Reste simple", encoding="utf-8")
    assert ensure_rules_file() is False
    assert read_rules().own_rules == ["Reste simple"]


def test_the_default_file_is_read_without_any_warning():
    assert DEFAULT.warnings == []
    assert "passion*" in DEFAULT.forbidden["fr"]
    assert "perfect fit" in DEFAULT.forbidden["en"]
    assert "en effet" in DEFAULT.openers
    assert DEFAULT.settings == {
        "min_words": 300,
        "max_words": 400,
        "max_first_person": 1,
    }
    assert len(DEFAULT.style) == 7
    assert len(DEFAULT.structure) == 3
    # The examples of section 4 are explanations, not rules.
    assert DEFAULT.own_rules == []


def test_a_file_of_the_windows_notepad_is_read(tmp_path):
    path = tmp_path / "regles.md"
    path.write_bytes(DEFAULT_TEXT.replace("\n", "\r\n").encode("utf-8-sig"))
    assert read_rules(path) == DEFAULT


def test_an_unreadable_file_gives_a_plain_message(tmp_path):
    path = tmp_path / "regles.md"
    path.write_bytes("é".encode("cp1252"))
    with pytest.raises(RulesError, match="illisible"):
        read_rules(path)


def test_wrong_lines_are_skipped_and_listed():
    text = (
        DEFAULT_TEXT.replace("| 400 |", "| quatre cents |")
        .replace("| Nombre de mots minimum | 300 |", "| Nombre de pages | 1 |")
        .replace("- perfect fit", "perfect fit")
    )
    rules = parse_rules(text)
    assert rules.settings["max_words"] == 400
    assert "perfect fit" not in rules.forbidden["en"]
    listed = "\n".join(rules.warnings)
    assert "« quatre cents » n'est pas un nombre, 400 est utilisé" in listed
    assert "réglage inconnu « Nombre de pages »" in listed
    assert "réglage manquant « Nombre de mots minimum »" in listed
    assert "une règle commence par « - »" in listed


def test_an_empty_list_means_no_rule():
    rules = parse_rules("## 1. Expressions interdites\n\n### En français\n")
    assert alerts("Ma passion du chiffre.", rules=rules) == []


# --- The structure --------------------------------------------------------------------


def test_the_portrait_replaces_the_default_structure_only():
    assert letter_structure(DEFAULT, None) == default_structure()
    assert letter_structure(DEFAULT, PORTRAIT) == [
        "une accroche, puis deux preuves.",
    ]
    edited = parse_rules("## 3. Structure\n- Deux paragraphes seulement.")
    assert letter_structure(edited, PORTRAIT) == ["Deux paragraphes seulement."]


def test_an_empty_structure_falls_back_on_the_portrait_then_the_default():
    empty = parse_rules("## 3. Structure")
    assert letter_structure(empty, PORTRAIT)[0].startswith("une accroche")
    assert letter_structure(empty, "Un portrait sans rubrique") == default_structure()


# --- The checks -----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "expression"),
    [
        ("Je suis PASSIONNÉE de données.", "passion*"),
        ("C’est avec enthousiasme que je postule.", "c'est avec enthousiasme"),
        ("Prête à  rejoindre vos équipes.", "rejoindre vos équipes"),
    ],
)
def test_a_forbidden_expression_is_found_with_its_sentence(text, expression):
    (alert,) = alerts(f"Le besoin est clair. {text}")
    assert f"« {expression} »" in alert
    assert text in alert


def test_the_list_follows_the_language_of_the_letter():
    assert alerts("This is a perfect fit.") == []
    assert len(alerts("This is a perfect fit.", language="en")) == 1


def test_the_names_of_the_offer_are_never_forbidden():
    text = "Chez Passion Voyages, les prix changent vite."
    assert alerts(text, names=["Passion Voyages", "Data Analyst"]) == []


def test_a_connector_is_forbidden_at_the_start_only():
    assert alerts("Le reporting a donc changé, car il était lent.") == []
    assert alerts("Par ailleurs, le reporting a changé.") == [
        "le paragraphe 1 commence par « par ailleurs »"
    ]
    # "car" is not the start of "carrière".
    assert alerts("Carrière et données vont ensemble.") == []


def test_sentences_in_a_row_starting_with_i():
    assert alerts("Je mesure. Les ventes suivent. Je corrige.") == []
    (alert,) = alerts("Je mesure. J'analyse. Je corrige.")
    assert "« J'analyse. »" in alert
    # The end of a paragraph and the start of the next one are not in a row.
    assert alerts("Je mesure.", "Je corrige.") == []
    assert len(alerts("I measure. I'm precise.", language="en")) == 1


def test_only_the_maximum_length_gives_an_alert():
    words = len(CONCLUSION.split())
    assert alerts("mot " * (400 - words)) == []
    # A sign alone is not a word.
    assert alerts("mot " * (400 - words) + ": «") == []
    assert alerts("mot " * (401 - words)) == ["401 mots, 400 au maximum"]
    assert alerts("Une lettre courte.") == []


# --- The guide ------------------------------------------------------------------------


@pytest.fixture
def profile(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    WORK.mkdir(parents=True)

    def write(portrait: str | None) -> None:
        content = {"style": {"style_portrait": portrait}}
        PROFILE_PATH.write_text(json.dumps(content), encoding="utf-8")

    write(None)
    return write


def test_the_guide_creates_the_file_then_shows_the_rules(profile, capsys):
    assert main(["fr"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("Fichier créé : user_data/regles_lettre.md\n")
    assert "- Paragraphe 1 : l'entreprise" in out
    assert "300 à 400 mots" in out
    assert "rejoindre vos équipes" in out
    assert "perfect fit" not in out
    assert "Portrait de style" not in out
    assert main(["en"]) == 0
    out = capsys.readouterr().out
    assert "Fichier créé" not in out
    assert "perfect fit" in out


def test_the_guide_shows_the_structure_of_the_portrait_once(profile, capsys):
    profile(PORTRAIT)
    main(["fr"])
    out = capsys.readouterr().out
    assert out.count("une accroche, puis deux preuves") == 1
    assert "- **Ton et registre** : direct." in out
    assert "Paragraphe 1" not in out


def test_the_guide_needs_the_profile(profile, capsys):
    PROFILE_PATH.unlink()
    assert main(["fr"]) == 1
    assert "introuvable" in capsys.readouterr().err
    assert not LETTER_RULES_PATH.exists()
