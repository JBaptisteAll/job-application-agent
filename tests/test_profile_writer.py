"""Tests for `write-profile`. Every value comes from fictional fixtures."""

import copy
import json
from pathlib import Path

import pytest

from job_application_agent.profile_writer import (
    AI_TEXTS_PATH,
    ANSWERS_PATH,
    OUTPUT_PATH,
    PROFILE_DATA_PATH,
    cause_fr,
    main,
    render_profil,
    skills_rows,
)

FIXTURES = Path(__file__).parent / "fixtures"
GENERATED_ON = "2026-12-03"


def load(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


@pytest.fixture
def profile():
    return load("profile_data_fictif.json")


@pytest.fixture
def answers():
    return load("onboarding_answers_fictif.json")


@pytest.fixture
def ai():
    return load("ai_texts_fictif.json")


def render(profile, answers, ai):
    return render_profil(profile, answers, ai, GENERATED_ON)


def front_matter(text: str) -> list[str]:
    _, block, _ = text.split("---\n", 2)
    return block.splitlines()


# --- Front matter and layout --------------------------------------------------


def test_file_starts_with_the_front_matter(profile, answers, ai):
    text = render(profile, answers, ai)
    assert text.startswith("---\n")
    assert front_matter(text) == [
        "schema_version: 1",
        "interface_language: fr",
        "archive_date: 2026-11-16",
        "generated_on: 2026-12-03",
        "reviewed: false",
    ]


def test_unknown_archive_date_stays_valid_yaml(profile, answers, ai):
    # `[À COMPLÉTER]` would be read as a list by YAML: `null` is used instead.
    profile["archive_date"] = None
    assert "archive_date: null" in front_matter(render(profile, answers, ai))


def test_about_text_follows_the_front_matter(profile, answers, ai):
    text = render(profile, answers, ai)
    after_front_matter = text.split("---\n", 2)[2]
    assert after_front_matter.lstrip().startswith("> **À propos de ce fichier**")


def test_sections_are_in_order(profile, answers, ai):
    text = render(profile, answers, ai)
    titles = [line for line in text.splitlines() if line.startswith("## ")]
    assert [title.split(".")[0] for title in titles] == [
        f"## {number}" for number in range(1, 14)
    ]


def test_experiences_and_projects_are_references(profile, answers, ai):
    text = render(profile, answers, ai)
    assert "Voir [`experiences.md`](experiences.md)." in text
    assert "Voir [`projets.md`](projets.md)." in text


# --- Sources ------------------------------------------------------------------


def test_values_carry_their_source(profile, answers, ai):
    text = render(profile, answers, ai)
    assert "- Prénom : Camille <!-- src: linkedin, Profile.csv -->" in text
    assert (
        "- Email : camille.martin@example.com <!-- src: linkedin, Email Addresses.csv -->"
        in text
    )
    assert (
        "- Postes visés : Data Analyst, Analytics Engineer <!-- src: user -->" in text
    )
    assert (
        "- Titre (FR) : Data Analyst | SQL · Python · Power BI <!-- src: ai -->" in text
    )


def test_text_blocks_carry_their_source_on_their_title(profile, answers, ai):
    text = render(profile, answers, ai)
    assert "### Résumé LinkedIn <!-- src: linkedin, Profile.csv -->" in text
    assert "### Points forts (FR) <!-- src: ai -->" in text


def test_table_source_is_inside_the_last_cell(profile, answers, ai):
    text = render(profile, answers, ai)
    assert "| Lyon et alentours | Lyon <!-- src: user --> |" in text
    assert "| SQL | SQL | oui <!-- src: linkedin, Skills.csv --> |" in text


# --- Placeholders -------------------------------------------------------------


def test_missing_archive_value_is_to_complete(profile, answers, ai):
    profile["identity"]["email"]["value"] = None
    text = render(profile, answers, ai)
    assert "- Email : [À COMPLÉTER] <!-- src: linkedin, Email Addresses.csv -->" in text


def test_missing_ai_texts_are_to_complete(profile, answers):
    text = render(profile, answers, {})
    assert "- Titre (FR) : [À COMPLÉTER] <!-- src: ai -->" in text
    assert "### Points forts (EN) <!-- src: ai -->\n\n[À COMPLÉTER]" in text
    assert "| SQL | [À COMPLÉTER] | non <!-- src: linkedin, Skills.csv --> |" in text


def test_hidden_answer_is_kept(profile, answers, ai):
    text = render(profile, answers, ai)
    assert "- GitHub : [NE PAS AFFICHER] <!-- src: user -->" in text


def test_skipped_required_answers_are_to_complete(profile, answers, ai):
    answers["target_roles"] = "[À COMPLÉTER]"
    answers["search_zones"] = "[À COMPLÉTER]"
    text = render(profile, answers, ai)
    assert "- Postes visés : [À COMPLÉTER] <!-- src: user -->" in text
    assert "| [À COMPLÉTER] | [À COMPLÉTER] <!-- src: user --> |" in text


def test_missing_optional_details_are_none(profile, answers, ai):
    text = render(profile, answers, ai)
    assert "- Ce que je ne veux pas : aucun <!-- src: user -->" in text
    assert "- Cause : aucun <!-- src: linkedin, Volunteering.csv -->" in text
    assert "| 2025-06 | aucun <!-- src: linkedin, Certifications.csv --> |" in text


def test_empty_volunteering_end_date_is_present(profile, answers, ai):
    text = render(profile, answers, ai)
    assert "- Fin : présent <!-- src: linkedin, Volunteering.csv -->" in text


def test_empty_sections_say_none(profile, answers, ai):
    for key in ["certifications", "languages", "volunteering", "education"]:
        profile[key] = []
    answers["misc"] = "aucun"
    text = render(profile, answers, ai)
    for title in [
        "## 5. Formation",
        "## 7. Certifications",
        "## 9. Langues",
        "## 10. Bénévolat",
        "## 13. Divers",
    ]:
        assert f"{title}\n\naucun" in text


# --- Identity -----------------------------------------------------------------


def test_phone_duplicates_are_removed(profile, answers, ai):
    text = render(profile, answers, ai)
    assert text.count("+33 6 00 00 00 00") == 1


def test_no_phone_is_to_complete(profile, answers, ai):
    profile["identity"]["phones"] = []
    text = render(profile, answers, ai)
    assert "- Téléphone : [À COMPLÉTER] <!-- src: user -->" in text


def test_portfolio_comes_from_the_portfolio_website(profile, answers, ai):
    text = render(profile, answers, ai)
    assert (
        "- Portfolio : https://example.com/camille <!-- src: linkedin, Profile.csv -->"
        in text
    )


def test_no_portfolio_website_is_to_complete(profile, answers, ai):
    for site in profile["identity"]["websites"]:
        site["label"]["value"] = "BLOG"
    text = render(profile, answers, ai)
    assert "- Portfolio : [À COMPLÉTER] <!-- src: user -->" in text


# --- Education ----------------------------------------------------------------


def test_field_of_study_comes_from_the_answers(profile, answers, ai):
    text = render(profile, answers, ai)
    assert "- Domaine : Statistiques <!-- src: user -->" in text


def test_field_of_study_without_answer_is_to_complete(profile, answers, ai):
    answers["education_fields"] = []
    text = render(profile, answers, ai)
    assert "- Domaine : [À COMPLÉTER] <!-- src: user -->" in text


# --- Skills -------------------------------------------------------------------


def names(rows):
    return [skill["name_fr"] for skill in rows]


def test_merged_skill_is_not_repeated(profile, ai):
    rows = names(skills_rows(profile, ai))
    assert "Power BI" in rows
    assert "Microsoft Power BI" not in rows


def test_invented_skill_is_ignored(profile, ai):
    ai["skills"].append(
        {"name": "Kubernetes", "name_fr": "Kubernetes", "name_en": "Kubernetes"}
    )
    assert "Kubernetes" not in names(skills_rows(profile, ai))


def test_forgotten_skill_keeps_its_archive_name(profile, ai):
    ai["skills"] = [skill for skill in ai["skills"] if skill["name"] != "Git"]
    rows = {skill["name_fr"]: skill for skill in skills_rows(profile, ai)}
    assert rows["Git"] == {
        "name_fr": "Git",
        "name_en": None,
        "featured": False,
    }


def test_skills_keep_the_archive_order(profile, ai):
    reversed_ai = copy.deepcopy(ai)
    reversed_ai["skills"].reverse()
    assert skills_rows(profile, reversed_ai) == skills_rows(profile, ai)


def test_skill_names_are_written_in_both_languages(profile, answers, ai):
    text = render(profile, answers, ai)
    assert (
        "| Statistiques | Statistics | non <!-- src: linkedin, Skills.csv --> |" in text
    )


def test_featured_skills_are_chosen_by_the_ai(profile, ai):
    featured = [
        skill["name_fr"] for skill in skills_rows(profile, ai) if skill["featured"]
    ]
    assert featured == ["SQL", "Python", "Power BI", "dbt"]


def test_featured_must_be_true_not_just_present(profile, ai):
    for skill in ai["skills"]:
        skill["featured"] = "oui"
    assert not any(skill["featured"] for skill in skills_rows(profile, ai))


# --- Languages and volunteering -----------------------------------------------


def test_language_level_is_translated_by_code(profile, answers, ai):
    text = render(profile, answers, ai)
    assert "| Langue | Niveau (FR) | Niveau (EN) |" in text
    assert (
        "| Français | Bilingue ou langue natale | Native or bilingual proficiency "
        "<!-- src: linkedin, Languages.csv --> |" in text
    )


def test_unknown_language_level_is_to_complete_in_french(profile, answers, ai):
    profile["languages"][0]["proficiency"]["value"] = "Very good"
    text = render(profile, answers, ai)
    assert "| Français | [À COMPLÉTER] | Very good" in text


@pytest.mark.parametrize(
    ("cause", "expected"),
    [
        ("environment", "Environnement"),
        ("scienceAndTechnology", "Sciences et technologies"),
        ("unknownCause", "unknownCause"),
        (None, None),
    ],
)
def test_cause_fr(cause, expected):
    assert cause_fr(cause) == expected


# --- Writing style and miscellaneous items ------------------------------------


def test_style_section_is_left_out_when_answer_is_none(profile, answers, ai):
    answers["style_sources"] = "aucun"
    text = render(profile, answers, ai)
    assert "## 12." not in text


def test_misc_items_have_their_translation(profile, answers, ai):
    text = render(profile, answers, ai)
    assert (
        "| centre d'intérêt | Escalade et randonnée | Climbing and hiking <!-- src: ai --> |"
        in text
    )


def test_missing_misc_translation_is_to_complete(profile, answers, ai):
    ai["misc_en"] = ["Climbing and hiking"]
    text = render(profile, answers, ai)
    assert (
        "| concours | Advent of Code 2025, 30 étoiles | [À COMPLÉTER] <!-- src: ai --> |"
        in text
    )


def test_pipe_in_a_cell_is_escaped(profile, answers, ai):
    answers["misc"][0]["text_fr"] = "Escalade | randonnée"
    text = render(profile, answers, ai)
    assert "Escalade \\| randonnée" in text


# --- Command ------------------------------------------------------------------


@pytest.fixture
def in_tmp(tmp_path, monkeypatch):
    """Run from an empty folder with the three fictional work files."""
    monkeypatch.chdir(tmp_path)
    (tmp_path / "work").mkdir()
    for path, name in [
        (PROFILE_DATA_PATH, "profile_data_fictif.json"),
        (ANSWERS_PATH, "onboarding_answers_fictif.json"),
        (AI_TEXTS_PATH, "ai_texts_fictif.json"),
    ]:
        (tmp_path / path).write_text(
            (FIXTURES / name).read_text(encoding="utf-8"), encoding="utf-8"
        )
    return tmp_path


def test_main_writes_profil_md(in_tmp, capsys):
    assert main([]) == 0
    text = (in_tmp / OUTPUT_PATH).read_text(encoding="utf-8")
    assert "reviewed: false" in text
    assert "0 valeur(s) [À COMPLÉTER]" in capsys.readouterr().out


def test_main_never_replaces_an_existing_profil_md(in_tmp, capsys):
    (in_tmp / OUTPUT_PATH).write_text("mes corrections", encoding="utf-8")
    assert main([]) == 1
    assert (in_tmp / OUTPUT_PATH).read_text(encoding="utf-8") == "mes corrections"
    assert "existe déjà" in capsys.readouterr().err


def test_main_replaces_profil_md_with_force(in_tmp):
    (in_tmp / OUTPUT_PATH).write_text("mes corrections", encoding="utf-8")
    assert main(["--force"]) == 0
    assert "reviewed: false" in (in_tmp / OUTPUT_PATH).read_text(encoding="utf-8")


def test_main_works_without_ai_texts(in_tmp, capsys):
    (in_tmp / AI_TEXTS_PATH).unlink()
    assert main([]) == 0
    assert "Aucun texte IA trouvé" in capsys.readouterr().out


def test_main_stops_without_answers(in_tmp, capsys):
    (in_tmp / ANSWERS_PATH).unlink()
    assert main([]) == 1
    assert "Fichier introuvable" in capsys.readouterr().err
    assert not (in_tmp / OUTPUT_PATH).exists()


def test_main_stops_on_invalid_json(in_tmp, capsys):
    (in_tmp / PROFILE_DATA_PATH).write_text("[1, 2]", encoding="utf-8")
    assert main([]) == 1
    assert "objet JSON valide" in capsys.readouterr().err
