"""Tests for the onboarding answers check. All answers are fictional."""

import json
from pathlib import Path

import pytest

from job_application_agent.language import set_language
from job_application_agent.onboarding_answers import (
    ANSWERS_PATH,
    FIELDS,
    HIDDEN,
    NO_STYLE,
    NONE,
    TO_COMPLETE,
    check_answers,
    main,
    summary,
)

VALID_ANSWERS = {
    "target_roles": ["Data Analyst", "Analytics Engineer"],
    "contract_types": ["CDI"],
    "search_zones": [{"zone": "Lyon et alentours", "cv_location": "Lyon"}],
    "remote": "hybride",
    "availability": "préavis",
    "long_term_ambition": "Data Engineer",
    "not_wanted": "N/A",
    "linkedin_url": "https://www.linkedin.com/in/camille-martin",
    "github_url": "https://github.com/camille-martin",
    "education_fields": [{"school": "École Exemple", "field": "Statistiques"}],
    "style_sources": "posts",
    "misc": [{"type": "centre d'intérêt", "text_fr": "Escalade et randonnée"}],
}

REQUIRED = [key for key, field in FIELDS.items() if field.required]
OPTIONAL = [key for key, field in FIELDS.items() if not field.required]


def answers_with(**changes):
    return dict(VALID_ANSWERS, **changes)


# --- Valid answers and normalization ------------------------------------------


def test_valid_answers_are_kept():
    answers, invalid = check_answers(VALID_ANSWERS)
    assert invalid == []
    for key, value in VALID_ANSWERS.items():
        assert answers[key] == value


def test_the_interface_language_comes_from_the_command_not_from_the_ai():
    answers, _ = check_answers(answers_with(interface_language="en"))
    assert answers["interface_language"] == "fr"
    set_language("en")
    answers, _ = check_answers(answers_with(interface_language="fr"))
    assert answers["interface_language"] == "en"
    assert answers["schema_version"] == 1


@pytest.mark.parametrize(
    ("key", "raw", "expected"),
    [
        ("contract_types", ["cdi", " Freelance "], ["CDI", "freelance"]),
        ("contract_types", "CDI, cdd", ["CDI", "CDD"]),
        ("contract_types", ["CDI", "cdi"], ["CDI"]),
        ("remote", "  Full   Remote ", "full remote"),
        ("remote", "indifferent", "indifférent"),
        ("availability", "IMMEDIATE", "immédiate"),
        ("style_sources", "Les deux", "les deux"),
        (
            "target_roles",
            "Data Analyst,  Analytics   Engineer",
            ["Data Analyst", "Analytics Engineer"],
        ),
        ("long_term_ambition", "  Data   Engineer ", "Data Engineer"),
        ("misc", "Aucun", NONE),
    ],
)
def test_answers_are_normalized(key, raw, expected):
    answers, invalid = check_answers(answers_with(**{key: raw}))
    assert invalid == []
    assert answers[key] == expected


def test_unknown_fields_are_left_out():
    answers, _ = check_answers(answers_with(salary="50k"))
    assert "salary" not in answers


# --- Special answers -----------------------------------------------------------


@pytest.mark.parametrize("skip", ["passer", " Passer ", "", None])
@pytest.mark.parametrize("key", [key for key in REQUIRED if key != "education_fields"])
def test_skipped_required_question_gives_to_complete(key, skip):
    raw = answers_with(**{key: skip})
    answers, invalid = check_answers(raw)
    assert invalid == []
    assert answers[key] == TO_COMPLETE


@pytest.mark.parametrize("key", OPTIONAL)
def test_skipped_optional_question_gives_none(key):
    answers, invalid = check_answers(answers_with(**{key: "passer"}))
    assert invalid == []
    assert answers[key] == (NO_STYLE if key == "style_sources" else NONE)


def test_missing_field_counts_as_skipped():
    raw = {key: value for key, value in VALID_ANSWERS.items() if key != "remote"}
    answers, invalid = check_answers(raw)
    assert invalid == []
    assert answers["remote"] == TO_COMPLETE


def test_empty_file_never_blocks():
    answers, invalid = check_answers({})
    assert invalid == []
    assert answers["target_roles"] == TO_COMPLETE
    assert answers["misc"] == NONE
    assert answers["education_fields"] == []


@pytest.mark.parametrize("key", ["linkedin_url", "github_url"])
def test_links_can_be_hidden(key):
    answers, invalid = check_answers(answers_with(**{key: "Ne pas afficher"}))
    assert invalid == []
    assert answers[key] == HIDDEN


def test_field_of_study_can_be_skipped_or_hidden_per_education():
    raw = answers_with(
        education_fields=[
            {"school": "École A", "field": "passer"},
            {"school": "École B", "field": "ne pas afficher"},
        ]
    )
    answers, invalid = check_answers(raw)
    assert invalid == []
    assert [entry["field"] for entry in answers["education_fields"]] == [
        TO_COMPLETE,
        HIDDEN,
    ]


@pytest.mark.parametrize("key", ["remote", "long_term_ambition", "target_roles"])
def test_hiding_is_refused_for_other_questions(key):
    _, invalid = check_answers(answers_with(**{key: "ne pas afficher"}))
    assert invalid == [key]


# --- Invalid answers -----------------------------------------------------------


@pytest.mark.parametrize(
    ("key", "raw"),
    [
        ("target_roles", ["A", "B", "C", "D"]),
        ("contract_types", ["CDI", "intérim"]),
        ("search_zones", [{"zone": "Lyon"}]),
        ("search_zones", [{"zone": f"Z{i}", "cv_location": "L"} for i in range(6)]),
        ("remote", "parfois"),
        ("availability", "dans 3 mois"),
        ("linkedin_url", "linkedin.com/in/camille"),
        ("linkedin_url", "https://www.linkedin.com/in/"),
        ("github_url", "https://gitlab.com/camille"),
        ("education_fields", [{"field": "Statistiques"}]),
        ("style_sources", "articles"),
        ("misc", [{"type": "sport", "text_fr": "Escalade"}]),
        ("misc", [{"type": "concours", "text_fr": ""}]),
    ],
)
def test_invalid_answers_are_listed_and_not_replaced(key, raw):
    answers, invalid = check_answers(answers_with(**{key: raw}))
    assert invalid == [key]
    assert key not in answers


@pytest.mark.parametrize("final", [False, True])
def test_the_command_can_run_again_on_its_own_result(final):
    # The user corrects an answer after reading the summary (#123).
    schools = [("École Exemple", "ne pas afficher"), ("Lycée Exemple", "passer")]
    first, _ = check_answers(
        answers_with(
            remote="passer",
            not_wanted="passer",
            linkedin_url="ne pas afficher",
            github_url="passer",
            education_fields=[
                {"school": school, "field": field} for school, field in schools
            ],
            misc="aucun",
        )
    )
    assert first["linkedin_url"] == HIDDEN
    assert first["github_url"] == TO_COMPLETE
    assert check_answers(first, final=final) == (first, [])


def test_final_run_replaces_invalid_answers_by_placeholders():
    raw = answers_with(remote="parfois", style_sources="articles", education_fields="?")
    answers, invalid = check_answers(raw, final=True)
    assert invalid == []
    assert answers["remote"] == TO_COMPLETE
    assert answers["style_sources"] == NO_STYLE
    assert answers["education_fields"] == []
    assert answers["availability"] == "préavis"


# --- Running the command -------------------------------------------------------


@pytest.fixture
def in_tmp(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    return tmp_path


def write_answers(folder, content):
    path = folder / ANSWERS_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    text = (
        content if isinstance(content, str) else json.dumps(content, ensure_ascii=False)
    )
    path.write_text(text, encoding="utf-8")
    return path


def test_main_rewrites_the_normalized_answers(in_tmp, capsys):
    path = write_answers(in_tmp, answers_with(remote="Hybride", github_url="passer"))

    assert main([]) == 0

    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["remote"] == "hybride"
    out = capsys.readouterr().out
    assert "Récapitulatif de tes réponses :" in out
    assert "| 9 | GitHub | [INCOMPLETE] |" in out


def test_main_lists_invalid_answers_and_changes_nothing(in_tmp, capsys):
    path = write_answers(in_tmp, answers_with(remote="parfois"))
    before = path.read_text(encoding="utf-8")

    assert main([]) == 1

    err = capsys.readouterr().err
    assert "Question 4 (remote)" in err
    assert "hybride" in err
    assert path.read_text(encoding="utf-8") == before


def test_main_final_never_fails_on_invalid_answers(in_tmp):
    path = write_answers(in_tmp, answers_with(remote="parfois"))
    assert main(["--final"]) == 0
    assert json.loads(path.read_text(encoding="utf-8"))["remote"] == TO_COMPLETE


def test_main_keeps_accents_readable_in_the_json(in_tmp):
    path = write_answers(in_tmp, VALID_ANSWERS)
    main([])
    assert "préavis" in path.read_text(encoding="utf-8")


def test_main_fails_clearly_without_answers_file(in_tmp, capsys):
    assert main([]) == 1
    err = capsys.readouterr().err
    assert "Aucune réponse trouvée" in err
    assert "Traceback" not in err


@pytest.mark.parametrize("content", ["{pas du json", "[1, 2]"])
def test_main_fails_clearly_on_a_broken_file(in_tmp, capsys, content):
    write_answers(in_tmp, content)
    assert main([]) == 1
    assert "pas un objet JSON valide" in capsys.readouterr().err


# --- Natural answers (issue #73) ----------------------------------------------


@pytest.mark.parametrize(
    ("key", "raw", "expected"),
    [
        ("remote", "indifférent.", "indifférent"),
        ("remote", "Indifférent !", "indifférent"),
        ("availability", "préavis.", "préavis"),
        ("style_sources", "les deux.", "les deux"),
        ("contract_types", "CDI.", ["CDI"]),
        ("contract_types", "CDI, alternance.", ["CDI", "alternance"]),
        ("target_roles", "Data Analyst.", ["Data Analyst"]),
        ("long_term_ambition", "Data Engineer.", "Data Engineer"),
        (
            "linkedin_url",
            "https://www.linkedin.com/in/camille-martin.",
            "https://www.linkedin.com/in/camille-martin",
        ),
    ],
)
def test_final_punctuation_is_ignored(key, raw, expected):
    answers, invalid = check_answers(answers_with(**{key: raw}))
    assert invalid == []
    assert answers[key] == expected


@pytest.mark.parametrize("skip", ["passer.", "Passer !"])
def test_skip_with_punctuation_is_still_a_skip(skip):
    answers, _ = check_answers(answers_with(remote=skip))
    assert answers["remote"] == TO_COMPLETE


@pytest.mark.parametrize("key", ["long_term_ambition", "not_wanted", "misc"])
@pytest.mark.parametrize("raw", ["non", "Non.", "aucune", "rien", "aucun."])
def test_no_means_none_for_optional_free_texts(key, raw):
    answers, invalid = check_answers(answers_with(**{key: raw}))
    assert invalid == []
    assert answers[key] == NONE


@pytest.mark.parametrize("key", ["linkedin_url", "github_url"])
@pytest.mark.parametrize("raw", ["non", "Non.", "ne pas afficher."])
def test_no_hides_the_links(key, raw):
    answers, invalid = check_answers(answers_with(**{key: raw}))
    assert invalid == []
    assert answers[key] == HIDDEN


@pytest.mark.parametrize("key", ["remote", "availability", "target_roles"])
def test_no_is_still_refused_for_required_choices(key):
    _, invalid = check_answers(answers_with(**{key: "non"}))
    assert invalid == [key]


def test_a_free_text_that_starts_with_no_is_kept():
    answers, _ = check_answers(answers_with(not_wanted="Non merci aux ESN."))
    assert answers["not_wanted"] == "Non merci aux ESN"


# --- Summary written by Python (issue #82) ----------------------------------

FIXTURES = Path(__file__).parent / "fixtures"


def fictional_answers():
    return json.loads((FIXTURES / "onboarding_answers_fictif.json").read_text("utf-8"))


def test_summary_shows_every_answer_in_order():
    lines = summary(fictional_answers()).split("\n")
    assert lines[:4] == [
        "Récapitulatif de tes réponses :",
        "",
        "| # | Question | Ta réponse |",
        "|---|---|---|",
    ]
    assert lines[4:16] == [
        "| 1 | Postes visés | Data Analyst, Analytics Engineer |",
        "| 2 | Types de contrat | CDI |",
        (
            "| 3 | Zones de recherche | Lyon et alentours → Lyon ; "
            "Île-de-France → Paris (mobilité) |"
        ),
        "| 4 | Télétravail | hybride |",
        "| 5 | Disponibilité | préavis |",
        "| 6 | Ambition à long terme | Data Engineer |",
        "| 7 | Postes ou entreprises à éviter | N/A |",
        "| 8 | LinkedIn | https://www.linkedin.com/in/camille-martin |",
        "| 9 | GitHub | [INVISIBLE] |",
        "| 10 | Domaine d'études | École Exemple : Statistiques |",
        "| 11 | Style d'écriture | posts |",
        (
            "| 12 | Divers | centre d'intérêt : Escalade et randonnée ; "
            "concours : Advent of Code 2025, 30 étoiles |"
        ),
    ]


def test_summary_without_anything_to_complete():
    text = summary(fictional_answers())
    assert "À compléter" not in text
    assert text.endswith(f"Écrit dans {ANSWERS_PATH.as_posix()}")


def test_summary_lists_what_to_complete_in_french():
    answers, _ = check_answers({}, final=True)
    answers["education_fields"] = [{"school": "École Exemple", "field": "[INCOMPLETE]"}]
    text = summary(answers)
    assert "| 8 | LinkedIn | [INCOMPLETE] |" in text
    assert "| 6 | Ambition à long terme | N/A |" in text
    assert "| 10 | Domaine d'études | École Exemple : [INCOMPLETE] |" in text
    assert (
        "À compléter plus tard dans user_data/profil.md : Postes visés, "
        "Types de contrat, Zones de recherche, Télétravail, Disponibilité, "
        "LinkedIn, GitHub, domaine d'études (École Exemple)."
    ) in text


def test_summary_without_education_shows_none():
    answers = fictional_answers()
    answers["education_fields"] = []
    assert "| 10 | Domaine d'études | N/A |" in summary(answers)


def test_summary_keeps_the_table_intact():
    answers = fictional_answers()
    answers["not_wanted"] = "ESN | grands groupes\nsans télétravail"
    assert (
        "| 7 | Postes ou entreprises à éviter | ESN \\| grands groupes "
        "sans télétravail |"
    ) in summary(answers)


def test_same_answers_give_the_same_summary_word_for_word():
    assert summary(fictional_answers()) == summary(fictional_answers())
