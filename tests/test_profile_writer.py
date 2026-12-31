"""Tests for `write-profile`. Every value comes from fictional fixtures."""

import copy
import json
import re
from pathlib import Path

import pytest

from job_application_agent.language import in_language
from job_application_agent.profile_writer import (
    cause_label,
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
    # `[INCOMPLETE]` would be read as a list by YAML: `null` is used instead.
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
    assert "- Email : [INCOMPLETE] <!-- src: linkedin, Email Addresses.csv -->" in text


def test_missing_ai_texts_are_to_complete(profile, answers):
    text = render(profile, answers, {})
    assert "- Titre (FR) : [INCOMPLETE] <!-- src: ai -->" in text
    assert "### Points forts (EN) <!-- src: ai -->\n\n[INCOMPLETE]" in text
    assert "| SQL | [INCOMPLETE] | non <!-- src: linkedin, Skills.csv --> |" in text


def test_hidden_answer_is_kept(profile, answers, ai):
    text = render(profile, answers, ai)
    assert "- GitHub : [INVISIBLE] <!-- src: user -->" in text


def test_skipped_required_answers_are_to_complete(profile, answers, ai):
    answers["target_roles"] = "[INCOMPLETE]"
    answers["search_zones"] = "[INCOMPLETE]"
    text = render(profile, answers, ai)
    assert "- Postes visés : [INCOMPLETE] <!-- src: user -->" in text
    assert "| [INCOMPLETE] | [INCOMPLETE] <!-- src: user --> |" in text


def test_missing_optional_details_are_none(profile, answers, ai):
    text = render(profile, answers, ai)
    assert "- Ce que je ne veux pas : N/A <!-- src: user -->" in text
    assert "- Cause : N/A <!-- src: linkedin, Volunteering.csv -->" in text
    assert "| 2025-06 | N/A <!-- src: linkedin, Certifications.csv --> |" in text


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
        assert f"{title}\n\nN/A" in text


# --- Identity -----------------------------------------------------------------


def test_phone_duplicates_are_removed(profile, answers, ai):
    text = render(profile, answers, ai)
    assert text.count("+33 6 00 00 00 00") == 1


def test_no_phone_is_to_complete(profile, answers, ai):
    profile["identity"]["phones"] = []
    text = render(profile, answers, ai)
    assert "- Téléphone : [INCOMPLETE] <!-- src: user -->" in text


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
    assert "- Portfolio : [INCOMPLETE] <!-- src: user -->" in text


# --- Education ----------------------------------------------------------------


def test_field_of_study_comes_from_the_answers(profile, answers, ai):
    text = render(profile, answers, ai)
    assert "- Domaine (FR) : Statistiques <!-- src: user -->" in text
    assert "- Domaine (EN) : Statistics <!-- src: ai -->" in text


def test_field_of_study_without_answer_is_to_complete(profile, answers, ai):
    answers["education_fields"] = []
    text = render(profile, answers, ai)
    assert "- Domaine (FR) : [INCOMPLETE] <!-- src: user -->" in text
    assert "- Domaine (EN) : [INCOMPLETE] <!-- src: user -->" in text


def test_the_degree_has_two_versions(profile, answers, ai):
    text = render(profile, answers, ai)
    source = "<!-- src: linkedin, Education.csv -->"
    assert f"- Diplôme (FR) : Licence Statistiques {source}" in text
    degree = "Bachelor's Degree in Statistics (Licence Statistiques)"
    assert f"- Diplôme (EN) : {degree} <!-- src: ai -->" in text


@pytest.mark.parametrize("language", ["fr", "en"])
def test_a_field_not_translated_keeps_the_answer_in_its_language(
    profile, answers, ai, language
):
    del ai["education"]
    with in_language(language):
        text = render(profile, answers, ai)
    other = "EN" if language == "fr" else "FR"
    assert re.search(rf"\({language.upper()}\) ?: Statistiques <!-- src: user", text)
    name = "Domaine" if language == "fr" else "Field of study"
    assert re.search(rf"- {name} \({other}\) ?: \[INCOMPLETE\]", text)


def test_a_hidden_field_is_hidden_in_both_languages(profile, answers, ai):
    answers["education_fields"] = [{"school": "École Exemple", "field": "[INVISIBLE]"}]
    text = render(profile, answers, ai)
    for language in ("FR", "EN"):
        assert f"- Domaine ({language}) : [INVISIBLE]" in text
    assert "Statistics <!--" not in text.split("## 6.")[0]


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


def test_language_level_is_written_by_code(profile, answers, ai):
    text = render(profile, answers, ai)
    assert "| Langue | Niveau (FR) | Niveau (EN) |" in text
    assert (
        "| Français | Langue maternelle | Native "
        "<!-- src: linkedin, Languages.csv --> |" in text
    )


@pytest.mark.parametrize(
    ("level", "expected"),
    [
        ("Elementary proficiency", "| Notions | Basic "),
        ("Limited working proficiency", "| Intermédiaire | Intermediate "),
        ("Professional working proficiency", "| Avancé | Advanced "),
        ("Full professional proficiency", "| Courant | Fluent "),
        (None, "| [INCOMPLETE] | [INCOMPLETE] "),
    ],
)
def test_language_level_uses_the_words_of_a_cv(profile, answers, ai, level, expected):
    profile["languages"][1]["proficiency"]["value"] = level
    assert f"| Anglais {expected}" in render(profile, answers, ai)


def test_two_native_languages_are_bilingual(profile, answers, ai):
    # Nothing in the archive tells which one is the mother tongue.
    level = profile["languages"][0]["proficiency"]["value"]
    profile["languages"][1]["proficiency"]["value"] = level
    text = render(profile, answers, ai)
    assert "| Français | Bilingue | Bilingual " in text
    assert "| Anglais | Bilingue | Bilingual " in text


def test_unknown_language_level_is_to_complete_in_french(profile, answers, ai):
    profile["languages"][0]["proficiency"]["value"] = "Very good"
    text = render(profile, answers, ai)
    assert "| Français | [INCOMPLETE] | Very good" in text


@pytest.mark.parametrize(
    ("cause", "expected"),
    [
        ("environment", "Environnement"),
        ("scienceAndTechnology", "Sciences et technologies"),
        ("unknownCause", "unknownCause"),
        (None, None),
    ],
)
def test_cause_label(cause, expected):
    assert cause_label(cause) == expected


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
        "| concours | Advent of Code 2025, 30 étoiles | [INCOMPLETE] <!-- src: ai --> |"
        in text
    )


def test_pipe_in_a_cell_is_escaped(profile, answers, ai):
    answers["misc"][0]["text_fr"] = "Escalade | randonnée"
    text = render(profile, answers, ai)
    assert "Escalade \\| randonnée" in text
