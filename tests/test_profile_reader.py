"""Tests for the reading of `profil.md` (issue #27). Every value is fictional."""

import json
from pathlib import Path

import pytest

from job_application_agent.profile_reader import (
    ReadError,
    has_placeholder,
    read_profil,
    read_text,
    read_value,
)
from job_application_agent.profile_writer import render_profil

FIXTURES = Path(__file__).parent / "fixtures"


def load(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def fictional_profil(ai: dict | None = None) -> str:
    """The text of a `profil.md` just written by `write-profile`."""
    return render_profil(
        load("profile_data_fictif.json"),
        load("onboarding_answers_fictif.json"),
        load("ai_texts_fictif.json") if ai is None else ai,
        "2026-12-03",
    )


@pytest.fixture
def text():
    return fictional_profil()


@pytest.fixture
def read(tmp_path):
    """Write a text to a file, read it, return its content and its warnings."""

    def run(text: str) -> tuple[dict, list[str]]:
        path = tmp_path / "profil.md"
        path.write_text(text, encoding="utf-8")
        profil, warnings = read_profil(path, "profil.md")
        return profil, [str(warning) for warning in warnings]

    return run


def edit(text: str, old: str, new: str) -> str:
    """Replace one part of the file, and check that it was there."""
    assert text.count(old) == 1, f"{text.count(old)} times: {old}"
    return text.replace(old, new)


def line_number(text: str, start: str) -> int:
    return next(
        number
        for number, line in enumerate(text.splitlines(), start=1)
        if line.startswith(start)
    )


def every_string(value) -> list[str]:
    if isinstance(value, dict):
        return [text for item in value.values() for text in every_string(item)]
    if isinstance(value, list):
        return [text for item in value for text in every_string(item)]
    return [value] if isinstance(value, str) else []


# --- The file written by write-profile ----------------------------------------


def test_the_file_of_write_profile_is_read_with_no_warning(read, text):
    profil, warnings = read(text)
    assert warnings == []
    assert profil["front_matter"] == {
        "schema_version": 1,
        "interface_language": "fr",
        "archive_date": "2026-11-16",
        "generated_on": "2026-12-03",
        "reviewed": False,
    }
    assert profil["identity"] == {
        "first_name": "Camille",
        "last_name": "Martin",
        "title_fr": "Data Analyst | SQL · Python · Power BI",
        "title_en": "Data Analyst | SQL · Python · Power BI",
        "email": "camille.martin@example.com",
        "phone": "+33 6 00 00 00 00",
        "linkedin_url": "https://www.linkedin.com/in/camille-martin",
        "portfolio": "https://example.com/camille",
        "github_url": None,
        "hidden_links": ["github_url"],
    }
    assert profil["search"] == {
        "target_roles": ["Data Analyst", "Analytics Engineer"],
        "contract_types": ["CDI"],
        "remote": "hybride",
        "availability": "préavis",
        "long_term_ambition": "Data Engineer",
        "not_wanted": None,
        "search_zones": [
            {"zone": "Lyon et alentours", "cv_location": "Lyon"},
            {"zone": "Île-de-France", "cv_location": "Paris (mobilité)"},
        ],
    }
    assert profil["positioning"]["strengths_en"] == (
        "Turns raw data into dashboards used every week by sales teams."
    )
    assert profil["education"] == [
        {
            "school": "École Exemple",
            "degree_fr": "Licence Statistiques",
            "degree_en": "Bachelor's Degree in Statistics (Licence Statistiques)",
            "field_fr": "Statistiques",
            "field_en": "Statistics",
            "start": "2022",
            "end": "2023",
            "details": "Club de data",
        }
    ]
    assert len(profil["skills"]) == 9
    assert profil["skills"][3] == {
        "skill_fr": "Excel",
        "skill_en": "Excel",
        "featured": False,
    }
    assert profil["certifications"] == [
        {
            "certification": "Certification Exemple",
            "authority": "Organisme Exemple",
            "certification_date": "2025-06",
            "url": None,
        }
    ]
    assert [item["language"] for item in profil["languages"]] == ["Français", "Anglais"]
    assert profil["volunteering"][0]["organization"] == "Association Exemple"
    assert profil["volunteering"][0]["cause"] is None
    assert profil["references_on_request"] is True
    assert profil["style"]["style_sources"] == "posts"
    assert profil["misc"][0]["text_en"] == "Climbing and hiking"


def test_no_comment_and_no_placeholder_in_the_result(read):
    """Without the AI texts, the file is full of `[INCOMPLETE]`."""
    text = fictional_profil(ai={})
    assert "[INCOMPLETE]" in text.split("## 1. ")[1]
    profil, warnings = read(text)
    assert warnings == []
    strings = every_string(profil)
    assert not [item for item in strings if has_placeholder(item) or "<!--" in item]
    assert profil["identity"]["title_fr"] is None
    assert profil["skills"][0]["skill_en"] is None


def test_empty_sections_give_empty_lists(read):
    data = load("profile_data_fictif.json")
    for key in ("education", "skills", "certifications", "languages", "volunteering"):
        data[key] = []
    answers = load("onboarding_answers_fictif.json") | {
        "misc": "aucun",
        "style_sources": "aucun",
    }
    profil, warnings = read(render_profil(data, answers, {}, "2026-12-03"))
    assert warnings == []
    for key in ("education", "certifications", "languages", "volunteering", "misc"):
        assert profil[key] == []
    assert profil["style"] == {"style_sources": None, "style_portrait": None}


def test_a_description_of_several_lines_is_read_whole(read):
    description = "Première ligne.\n\n- Suivi : des dons\n- Bilan annuel"
    data = load("profile_data_fictif.json")
    data["volunteering"][0]["description"]["value"] = description
    answers = load("onboarding_answers_fictif.json")
    profil, warnings = read(render_profil(data, answers, {}, "2026-12-03"))
    assert warnings == []
    assert profil["volunteering"][0]["description"] == description


# --- Edits made by the user ---------------------------------------------------


def test_spaces_case_and_removed_comments_do_not_matter(read, text):
    text = edit(
        text,
        "- Prénom : Camille <!-- src: linkedin, Profile.csv -->",
        "\n  *  prénom:   Zoé  \n",
    )
    text = edit(text, "## 5. Formation\n", "##  5. formation  \n\n\n")
    text = edit(text, "## 12. Style d'écriture", "## 12. Style d’écriture")
    profil, warnings = read(text)
    assert warnings == []
    assert profil["identity"]["first_name"] == "Zoé"
    assert profil["education"][0]["school"] == "École Exemple"
    assert profil["style"]["style_sources"] == "posts"


def test_windows_file_with_a_mark_at_the_start(tmp_path, text):
    path = tmp_path / "profil.md"
    path.write_bytes(b"\xef\xbb\xbf" + text.replace("\n", "\r\n").encode())
    profil, warnings = read_profil(path, "profil.md")
    assert warnings == []
    assert profil["identity"]["last_name"] == "Martin"


def test_reviewed_is_read(read, text):
    text = edit(text, "reviewed: false\n---", "reviewed: true\n---")
    assert read(text)[0]["front_matter"]["reviewed"] is True


def test_a_comment_left_open_does_not_hide_the_next_lines(read, text):
    text = edit(
        text,
        "- Nom : Martin <!-- src: linkedin, Profile.csv -->",
        "- Nom : Martin <!-- src: linkedin",
    )
    profil, warnings = read(text)
    assert warnings == []
    assert profil["identity"]["last_name"] == "Martin"
    assert profil["identity"]["title_fr"] is not None


def test_a_renamed_section_is_found_by_its_number(read, text):
    profil, warnings = read(edit(text, "## 5. Formation", "## 5. Mes études"))
    assert warnings == []
    assert len(profil["education"]) == 1


def test_rows_and_columns_can_be_added_moved_and_removed(read, text):
    before, rest = text.split("## 13. Divers\n")
    text = (
        before + "## 13. Divers\n\n"
        "| Texte (EN) | Type | Texte (FR) |\n"
        "|:---|---|---:|\n\n"
        "| Chess \\| Go | centre d'intérêt | Échecs \\| Go |\n"
    )
    profil, warnings = read(text)
    assert rest and warnings == []
    assert profil["misc"] == [
        {
            "misc_type": "centre d'intérêt",
            "text_fr": "Échecs | Go",
            "text_en": "Chess | Go",
        }
    ]


def test_an_entry_added_by_the_user(read, text):
    text = edit(
        text,
        "## 6. Compétences",
        "### Université Exemple\n\n- Diplôme : Master\n\n## 6. Compétences",
    )
    profil, warnings = read(text)
    assert warnings == []
    assert profil["education"][1]["school"] == "Université Exemple"
    assert profil["education"][1]["degree_fr"] == "Master"


# --- What must never be shown -------------------------------------------------


@pytest.mark.parametrize(
    "value",
    [
        "[INCOMPLETE]",
        "[INVISIBLE]",
        "[ne pas afficher]",
        "NE PAS AFFICHER",
        "`[INVISIBLE]`",
        "[A COMPLETER]",
        "aucun",
        "Aucun.",
        "",
        "  ",
        "Data Analyst chez [INCOMPLETE]",
        "[XX ?] clients",
        "[CHIFFRE?] clients",
    ],
)
def test_values_never_shown(value):
    assert read_value(value) is None


def test_a_hidden_link_is_not_a_link_to_complete(read, text):
    link = "https://www.linkedin.com/in/camille-martin"
    for value, hidden in [
        ("[INVISIBLE]", ["linkedin_url", "github_url"]),
        ("[INCOMPLETE]", ["github_url"]),
    ]:
        profil, warnings = read(edit(text, link, value))
        assert warnings == []
        assert profil["identity"]["linkedin_url"] is None
        assert profil["identity"]["hidden_links"] == hidden


def test_a_hidden_phone_is_not_in_the_result(read, text):
    text = edit(text, "Téléphone : +33 6 00 00 00 00", "Téléphone : [INVISIBLE]")
    profil, warnings = read(text)
    assert warnings == []
    assert profil["identity"]["phone"] is None


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("Un texte.\n\nUn autre.", "Un texte.\n\nUn autre."),
        ("Gain de temps. Aide [XX ?] équipes. Écoute.", "Gain de temps. Écoute."),
        ("Aide env. [XX ?] équipes. Écoute.", "Écoute."),
        ("- Aide [XX ?] équipes\n- Écoute", "- Écoute"),
        ("Aide [XX ?]\néquipes. Écoute.", "Écoute."),
        ("Aide [XX ?] équipes.", None),
        # The user hid the text without deleting it.
        ("[INVISIBLE]\nAncien texte. Suite.", None),
    ],
)
def test_long_texts_lose_only_the_sentences_to_leave_out(value, expected):
    assert read_text(value) == expected


def test_a_hidden_description_hides_all_its_lines(read, text):
    text = edit(
        text,
        "- Description : Analyse",
        "- Description : [INVISIBLE]\nAncien texte.\nAnalyse",
    )
    assert read(text)[0]["volunteering"][0]["description"] is None


def test_a_hidden_name_hides_the_whole_row_or_entry(read, text):
    text = edit(text, "| Docker | Docker |", "| [INVISIBLE] | Docker |")
    text = edit(text, "- École : École Exemple", "- École : [INVISIBLE]")
    profil, warnings = read(text)
    assert warnings == []
    assert "Docker" not in every_string(profil["skills"])
    assert profil["education"] == []


def test_a_zone_with_no_location_to_show_is_kept(read, text):
    text = edit(text, "| Lyon <!--", "| [INVISIBLE] <!--")
    zones = read(text)[0]["search"]["search_zones"]
    assert zones[0] == {"zone": "Lyon et alentours", "cv_location": None}


# --- Lines that are not understood --------------------------------------------


def test_unknown_lines_are_skipped_and_listed(read, text):
    text = edit(text, "- Nom : Martin", "- Twitter : @camille\n- Nom : Martin")
    text = edit(text, "| Git | Git | non", "| Git | non")
    text = edit(text, "| Excel | Excel | non", "| Excel | Excel | peut-être")
    profil, warnings = read(text)
    assert warnings == [
        (
            f"profil.md, ligne {line_number(text, '- Twitter')} : ligne non comprise, "
            "ignorée : « - Twitter : @camille »"
        ),
        (
            f"profil.md, ligne {line_number(text, '| Excel')} : « oui » ou « non » "
            "attendu, lu « peut-être »"
        ),
        (
            f"profil.md, ligne {line_number(text, '| Git')} : 3 colonnes attendues, "
            "2 lues, ligne ignorée : « | Git | non | »"
        ),
    ]
    assert profil["identity"]["last_name"] == "Martin"
    assert profil["skills"][3]["featured"] is None
    assert len(profil["skills"]) == 8


def test_a_field_written_twice_keeps_the_first_one(read, text):
    text = edit(text, "- Nom : Martin", "- Nom : Durand\n- Nom : Martin")
    profil, warnings = read(text)
    assert profil["identity"]["last_name"] == "Durand"
    assert len(warnings) == 1
    assert "champ en double, ignoré : « Nom »" in warnings[0]


def test_unknown_and_missing_sections_are_listed(read, text):
    profil, warnings = read(edit(text, "## 9. Langues", "## Langues parlées"))
    assert profil["languages"] == []
    assert warnings == [
        "profil.md : section absente : « 9. Langues »",
        (
            f"profil.md, ligne {line_number(text, '## 9.')} : section inconnue, "
            "ignorée : « Langues parlées »"
        ),
    ]


def test_a_renamed_column_does_not_lose_the_table(read, text):
    profil, warnings = read(edit(text, "| Langue | Niveau", "| Idiome | Niveau"))
    assert len(profil["languages"]) == 2
    assert len(warnings) == 1


# --- Files that cannot be read at all -----------------------------------------


def test_missing_file(tmp_path):
    with pytest.raises(ReadError, match="profil.md : fichier introuvable"):
        read_profil(tmp_path / "profil.md", "profil.md")


def test_file_not_in_utf8(tmp_path, text):
    path = tmp_path / "profil.md"
    path.write_bytes(text.encode("cp1252", errors="replace"))
    with pytest.raises(ReadError, match="UTF-8"):
        read_profil(path, "profil.md")


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda text: "", "le fichier est vide"),
        (lambda text: text.removeprefix("---\n"), "ligne 1 : le fichier doit"),
        (
            lambda text: text.replace("reviewed: false\n---", "reviewed: false"),
            "ligne 1 : la ligne « --- »",
        ),
        (lambda text: text.split("## 1. ")[0], "aucune section reconnue"),
    ],
)
def test_broken_files_give_a_clear_message(read, text, change, message):
    with pytest.raises(ReadError, match=message):
        read(change(text))
