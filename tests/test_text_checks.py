"""Tests for the `check-texts` command. Every value comes from fictional fixtures."""

import copy
import json
from pathlib import Path

import pytest

from job_application_agent.paths import WORK
from job_application_agent.text_checks import (
    AI_TEXTS_PATH,
    PROFILE_DATA_PATH,
    check_style_portrait,
    check_texts,
    count_words,
    main,
)

FIXTURES = Path(__file__).parent / "fixtures"


def load(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def words(number: int) -> str:
    """A fictional text of exactly `number` words."""
    return " ".join(["mot"] * number)


@pytest.fixture
def profile():
    """The fictional profile, with a project text long enough for 120 words."""
    data = load("profile_data_fictif.json")
    data["projects"][0]["description"]["value"] = words(200)
    return data


@pytest.fixture
def ai():
    """The fictional AI texts, made valid: the summaries get 130 words."""
    texts = load("ai_texts_fictif.json")
    project = texts["projects"]["suivi-des-ventes"]
    project["summary_fr"] = words(130)
    project["summary_en"] = words(130)
    project["stack"] = ["Python", "power bi"]
    return texts


def messages(problems) -> list[str]:
    return [str(problem) for problem in problems]


# --- Words --------------------------------------------------------------------


@pytest.mark.parametrize(
    "text, expected",
    [
        ("L'équipe suit 12 indicateurs.", 4),
        ("Tableau-de-bord Power BI", 3),
        ("Cut reporting by [XX ?] hours", 5),
        ("", 0),
    ],
)
def test_count_words(text, expected):
    assert count_words(text) == expected


# --- Valid texts --------------------------------------------------------------


def test_valid_texts_have_no_problem(profile, ai):
    assert check_texts(profile, ai) == []


def test_project_without_archive_text_expects_nothing(profile, ai):
    del ai["projects"]["analyse-rh"]
    assert check_texts(profile, ai) == []


def test_position_without_description_expects_its_title_and_location(profile, ai):
    entry = profile["experiences"][0]
    entry["description"]["value"] = None
    texts = ai["experiences"][entry["id"]]
    del texts["bullets"]
    assert check_texts(profile, ai) == []

    del texts["title_en"], texts["location_fr"]
    assert [p.field for p in check_texts(profile, ai)] == ["title_en", "location_fr"]

    ai["experiences"] = {}
    assert [p.where for p in check_texts(profile, ai)] == [entry["id"]]


def test_position_without_description_must_have_no_point(profile, ai):
    profile["experiences"][0]["description"]["value"] = None
    (problem,) = check_texts(profile, ai)
    assert problem.field == "bullets"
    assert "retire les points" in problem.message
    assert not problem.blocking


def test_position_with_nothing_to_translate_expects_nothing(profile, ai):
    for key in ("description", "title", "location"):
        profile["experiences"][0][key]["value"] = None
    ai["experiences"] = {}
    assert check_texts(profile, ai) == []


# --- Blocking problems --------------------------------------------------------


def test_unknown_identifier_is_blocking(profile, ai):
    ai["projects"]["projet-invente"] = copy.deepcopy(ai["projects"]["suivi-des-ventes"])
    problems = check_texts(profile, ai)
    assert [p.blocking for p in problems] == [True]
    assert "projet-invente" in messages(problems)[0]


@pytest.mark.parametrize(
    "change, field",
    [
        (lambda ai: ai.update(skills="SQL"), "skills"),
        (lambda ai: ai.update(title_fr=["Data Analyst"]), "title_fr"),
        (
            lambda ai: ai["experiences"]["exemple-sa-2024-03"].update(
                bullets="un point"
            ),
            "bullets",
        ),
        (
            lambda ai: ai["experiences"]["exemple-sa-2024-03"]["bullets"].append(
                "un point"
            ),
            "b4",
        ),
        (lambda ai: ai["projects"]["suivi-des-ventes"].update(stack="Python"), "stack"),
        (
            lambda ai: ai["projects"]["suivi-des-ventes"].update(summary_en=130),
            "summary_en",
        ),
    ],
)
def test_wrong_type_is_blocking(profile, ai, change, field):
    change(ai)
    problems = check_texts(profile, ai)
    assert problems and all(p.blocking for p in problems)
    assert any(p.field == field for p in problems)


# --- Problems to review -------------------------------------------------------


@pytest.mark.parametrize("count", [2, 9])
def test_bullet_count_outside_3_to_8(profile, ai, count):
    bullet = {"fr": "Un point", "en": "A point"}
    ai["experiences"]["exemple-sa-2024-03"]["bullets"] = [bullet] * count
    assert messages(check_texts(profile, ai)) == [
        f"- exemple-sa-2024-03 · bullets : {count} points (attendu 3 à 8)"
    ]


def test_summary_over_150_words(profile, ai):
    ai["projects"]["suivi-des-ventes"]["summary_en"] = words(151)
    assert messages(check_texts(profile, ai)) == [
        "- suivi-des-ventes · summary_en : 151 mots (attendu 120 à 150)"
    ]


SHORT = (
    "mots (attendu 120 à 150) : ajoute un fait de la description pas encore "
    "utilisé, dans les deux langues, ou laisse le résumé tel quel s'il n'en "
    "reste aucun"
)


def test_one_short_language_is_not_flagged(profile, ai):
    # Seen in a real run (#87): the English version was 1 word short while
    # the French one was fine, and the AI added filler to reach 120 words.
    ai["projects"]["suivi-des-ventes"]["summary_en"] = words(119)
    assert check_texts(profile, ai) == []


def test_both_short_languages_ask_for_an_unused_fact(profile, ai):
    project = ai["projects"]["suivi-des-ventes"]
    project["summary_fr"] = words(110)
    project["summary_en"] = words(105)
    assert messages(check_texts(profile, ai)) == [
        f"- suivi-des-ventes · summary_fr : 110 {SHORT}",
        f"- suivi-des-ventes · summary_en : 105 {SHORT}",
    ]


def test_a_short_summary_next_to_a_missing_one_is_flagged(profile, ai):
    project = ai["projects"]["suivi-des-ventes"]
    project["summary_fr"] = words(100)
    project["summary_en"] = None
    assert messages(check_texts(profile, ai)) == [
        f"- suivi-des-ventes · summary_fr : 100 {SHORT}",
        "- suivi-des-ventes · summary_en : texte manquant",
    ]


@pytest.mark.parametrize("count", [60, 151])
def test_short_archive_text_allows_a_short_summary_only(profile, ai, count):
    profile["projects"][0]["description"]["value"] = words(80)
    ai["projects"]["suivi-des-ventes"]["summary_en"] = words(count)
    expected = (
        []
        if count == 60
        else ["- suivi-des-ventes · summary_en : 151 mots (attendu 120 à 150)"]
    )
    assert messages(check_texts(profile, ai)) == expected


@pytest.mark.parametrize("count", [120, 150])
def test_summary_limits_are_included(profile, ai, count):
    ai["projects"]["suivi-des-ventes"]["summary_fr"] = words(count)
    assert check_texts(profile, ai) == []


def test_missing_texts_are_listed(profile, ai):
    del ai["strengths_en"]
    ai["experiences"]["exemple-sa-2024-03"]["bullets"][0]["en"] = " "
    ai["projects"]["suivi-des-ventes"]["summary_fr"] = None
    assert messages(check_texts(profile, ai)) == [
        "- ai_texts.json · strengths_en : texte manquant",
        "- exemple-sa-2024-03 · b1 EN : texte manquant",
        "- suivi-des-ventes · summary_fr : texte manquant",
    ]


def test_forgotten_entry_is_listed(profile, ai):
    del ai["experiences"]["exemple-sa-2024-03"]
    assert messages(check_texts(profile, ai)) == [
        "- exemple-sa-2024-03 · experiences : texte manquant"
    ]


def test_skill_absent_from_the_archive(profile, ai):
    ai["skills"].append(
        {"name": "Kubernetes", "name_fr": "Kubernetes", "name_en": "Kubernetes"}
    )
    assert messages(check_texts(profile, ai)) == [
        "- skills[10] · name : « Kubernetes » absent de l'archive, ignoré"
    ]


def test_forgotten_archive_skill(profile, ai):
    ai["skills"] = [s for s in ai["skills"] if s["name"] != "Git"]
    assert messages(check_texts(profile, ai)) == [
        "- skills · name : « Git » de l'archive oublié"
    ]


def test_empty_stack_is_not_flagged(profile, ai):
    ai["projects"]["suivi-des-ventes"]["stack"] = []
    assert check_texts(profile, ai) == []


def test_stack_accepts_a_merged_archive_name(profile, ai):
    ai["projects"]["suivi-des-ventes"]["stack"].append("Microsoft Power BI")
    assert check_texts(profile, ai) == []


def test_stack_tool_outside_the_profile(profile, ai):
    ai["projects"]["suivi-des-ventes"]["stack"].append("Kubernetes")
    assert messages(check_texts(profile, ai)) == [
        "- suivi-des-ventes · stack : « Kubernetes » n'est pas une compétence du profil, retiré"
    ]


# --- Command ------------------------------------------------------------------


@pytest.fixture
def in_tmp(tmp_path, monkeypatch, profile, ai):
    """Run from an empty folder with the two fictional work files."""
    monkeypatch.chdir(tmp_path)
    (tmp_path / WORK).mkdir(parents=True)

    def write(texts: dict) -> None:
        (tmp_path / AI_TEXTS_PATH).write_text(json.dumps(texts), encoding="utf-8")

    (tmp_path / PROFILE_DATA_PATH).write_text(json.dumps(profile), encoding="utf-8")
    write(ai)
    return write


def test_main_without_problem(in_tmp, capsys):
    assert main([]) == 0
    assert "aucun problème" in capsys.readouterr().out


def short_summaries(ai) -> None:
    ai["projects"]["suivi-des-ventes"]["summary_fr"] = words(100)
    ai["projects"]["suivi-des-ventes"]["summary_en"] = words(100)


def test_main_asks_once_then_lets_final_pass(in_tmp, ai, capsys):
    short_summaries(ai)
    in_tmp(ai)
    assert main([]) == 1
    assert "Textes à reprendre (une seule fois)" in capsys.readouterr().err
    assert main(["--final"]) == 0
    out = capsys.readouterr().out
    assert "À relire dans les fichiers" in out
    assert "100 mots" in out


def test_main_final_still_stops_on_blocking(in_tmp, ai, capsys):
    ai["experiences"]["experience-inventee"] = {}
    in_tmp(ai)
    assert main(["--final"]) == 1
    assert "Bloquant" in capsys.readouterr().err


def test_main_never_changes_the_texts(in_tmp, ai, tmp_path):
    short_summaries(ai)
    in_tmp(ai)
    before = (tmp_path / AI_TEXTS_PATH).read_text(encoding="utf-8")
    main(["--final"])
    assert (tmp_path / AI_TEXTS_PATH).read_text(encoding="utf-8") == before


@pytest.mark.parametrize("content", [None, "pas du JSON", "[1, 2]"])
def test_main_unreadable_texts_are_blocking(in_tmp, tmp_path, capsys, content):
    if content is None:
        (tmp_path / AI_TEXTS_PATH).unlink()
    else:
        (tmp_path / AI_TEXTS_PATH).write_text(content, encoding="utf-8")
    assert main(["--final"]) == 1
    assert "Bloquant" in capsys.readouterr().err


def test_main_lists_number_alerts_without_asking_the_ai(in_tmp, ai, capsys):
    bullet = ai["experiences"]["exemple-sa-2024-03"]["bullets"][0]
    bullet["fr"] = "Conception de 12 tableaux de bord"
    bullet["en"] = "Designed 12 dashboards"
    in_tmp(ai)
    assert main([]) == 0
    out = capsys.readouterr().out
    assert "Chiffres à vérifier à la relecture" in out
    assert "exemple-sa-2024-03 · b1 FR : chiffres absents de l'archive : 12" in out


def test_main_asks_the_ai_only_for_the_texts_to_review(in_tmp, ai, capsys):
    short_summaries(ai)
    bullet = ai["experiences"]["exemple-sa-2024-03"]["bullets"][0]
    bullet["fr"] = "Conception de 12 tableaux de bord"
    bullet["en"] = "Designed 12 dashboards"
    in_tmp(ai)
    assert main([]) == 1
    err = capsys.readouterr().err
    assert "100 mots" in err
    assert "chiffres absents" not in err
    assert main(["--final"]) == 0
    out = capsys.readouterr().out
    assert "100 mots" in out
    assert "chiffres absents de l'archive : 12" in out


# --- Style portrait (issue #76) ------------------------------------------------

STYLE = {
    "style_sources": "les deux",
    "ready": True,
    "posts": [
        {
            "date": "2026-11-10",
            "text": "Cette semaine j'ai enfin terminé mon tableau de bord "
            "sur les ventes régionales de l'entreprise.",
        }
    ],
    "letters": [{"file": "lettre.docx", "start": "salutation", "text": "Le corps."}],
}

SECTION_TEXT = " ".join(["Ton direct, phrases courtes, exemples concrets."] * 5)
PORTRAIT = "\n".join(
    f"- **{section}** : {SECTION_TEXT}"
    for section in [
        "Ton et registre",
        "Phrases et rythme",
        "Vocabulaire",
        "Structure d'une lettre",
        "À éviter",
    ]
)


def portrait_problems(portrait, style=STYLE):
    ai = {} if portrait is None else {"style_portrait": portrait}
    return [problem.message for problem in check_style_portrait(ai, style)]


def test_a_good_portrait_has_no_problem():
    assert portrait_problems(PORTRAIT) == []


def test_no_sources_means_nothing_to_check():
    assert portrait_problems(None, {}) == []
    assert portrait_problems(None, {**STYLE, "ready": False}) == []


def test_a_missing_portrait_is_to_review():
    assert portrait_problems(None) == ["texte manquant"]


@pytest.mark.parametrize("repeat", [1, 30])
def test_a_portrait_too_short_or_too_long_is_to_review(repeat):
    portrait = PORTRAIT.replace(SECTION_TEXT, " ".join(["Ton direct."] * repeat))
    problems = portrait_problems(portrait)
    assert len(problems) == 1
    assert problems[0].endswith("mots (attendu 120 à 250)")


def test_a_missing_section_is_to_review():
    portrait = PORTRAIT.replace("**À éviter**", "À éviter").replace(
        "**Vocabulaire**", "Mots"
    )
    assert portrait_problems(portrait) == [
        "rubrique(s) manquante(s) : **Vocabulaire**, **À éviter**"
    ]


def test_sections_are_found_with_or_without_a_dash_and_any_case():
    portrait = PORTRAIT.replace("- **Ton et registre**", "**ton et registre**")
    assert portrait_problems(portrait) == []


def test_eight_words_copied_from_a_source_are_to_review():
    portrait = (
        PORTRAIT + " Exemple : « j'ai enfin terminé mon tableau de bord sur "
        "les ventes »."
    )
    problems = portrait_problems(portrait)
    assert len(problems) == 1
    assert problems[0].startswith(
        "reprend mot pour mot une source (« j'ai enfin terminé mon tableau de bord "
    )


def test_seven_words_from_a_source_are_accepted():
    portrait = PORTRAIT + " Il écrit souvent « mon tableau de bord sur les ventes »."
    assert portrait_problems(portrait) == []


def test_the_copy_check_ignores_case():
    portrait = PORTRAIT + " CETTE SEMAINE J'AI ENFIN TERMINÉ MON TABLEAU DE BORD."
    assert len(portrait_problems(portrait)) == 1


def test_check_texts_reads_the_style_sources(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    WORK.mkdir(parents=True)
    for name, target in (
        ("profile_data_fictif.json", PROFILE_DATA_PATH),
        ("ai_texts_fictif.json", AI_TEXTS_PATH),
    ):
        target.write_text((FIXTURES / name).read_text(encoding="utf-8"), "utf-8")
    assert main(["--final"]) == 0
    assert "style_portrait" not in capsys.readouterr().out
    (WORK / "style_sources.json").write_text(json.dumps(STYLE), encoding="utf-8")
    assert main(["--final"]) == 0
    assert "style_portrait : rubrique(s) manquante(s)" in capsys.readouterr().out


# --- The education (issue #136) -----------------------------------------------


ANSWERS = {"education_fields": [{"school": "École Exemple", "field": "Statistiques"}]}


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        ({}, []),
        ({"degree_en": ""}, ["- École Exemple · degree_en : texte manquant"]),
        ({"field_fr": None}, ["- École Exemple · field_fr : texte manquant"]),
        (
            {"degree_fr": "Licence de statistiques"},
            [
                (
                    "- École Exemple · degree : une des deux versions doit être "
                    "« Licence Statistiques », sans changement"
                )
            ],
        ),
        # A level that the archive does not give.
        (
            {"degree_en": "Bachelor's Degree, EQF level 6 (Licence Statistiques)"},
            ["- École Exemple · degree_en : chiffres absents de l'archive : 6"],
        ),
    ],
)
def test_the_degree_and_the_field_have_two_versions(profile, ai, change, expected):
    ai["education"][0] |= change
    assert messages(check_texts(profile, ai, answers=ANSWERS)) == expected


@pytest.mark.parametrize("field", ["[INVISIBLE]", "[INCOMPLETE]"])
def test_a_field_not_given_expects_no_translation(profile, ai, field):
    ai["education"][0] |= {"field_fr": None, "field_en": None}
    answers = {"education_fields": [{"school": "École Exemple", "field": field}]}
    assert messages(check_texts(profile, ai, answers=answers)) == []


@pytest.mark.parametrize(
    "education",
    [
        "Licence",
        ["Licence"],
        [{"school": "École Exemple", "degree": "Master"}],
        [{"school": "École Exemple", "degree": "Licence Statistiques", "field_en": 3}],
    ],
)
def test_a_wrong_education_is_blocking(profile, ai, education):
    ai["education"] = education
    problems = check_texts(profile, ai, answers=ANSWERS)
    assert problems and all(problem.blocking for problem in problems)
