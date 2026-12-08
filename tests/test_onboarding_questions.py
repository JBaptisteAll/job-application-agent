"""Tests for the onboarding messages (issue #73). Every value is fictional."""

import copy
import json
from pathlib import Path

import pytest

from job_application_agent.onboarding_questions import (
    INTRO,
    build_questions,
    education_name,
    find_github,
    split_location,
)

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def profile() -> dict:
    path = FIXTURES / "profile_data_fictif.json"
    return json.loads(path.read_text(encoding="utf-8"))


def by_key(questions: dict, key: str) -> list[dict]:
    return [item for item in questions["questions"] if item["key"] == key]


def field(value):
    return {"value": value, "source": {"file": "Profile.csv", "column": "X"}}


# --- Splitting the LinkedIn location ------------------------------------------------


@pytest.mark.parametrize(
    ("location", "expected"),
    [
        (
            "Paris, Île-de-France, France",
            {"cv_location": "Paris", "zone": "Île-de-France"},
        ),
        (
            "Lyon, Auvergne-Rhône-Alpes, France",
            {"cv_location": "Lyon", "zone": "Auvergne-Rhône-Alpes"},
        ),
        (
            "Île-de-France, France",
            {"cv_location": "Île-de-France", "zone": "Île-de-France"},
        ),
        ("France", {"cv_location": "France", "zone": "France"}),
        (
            "  Paris ,  Île-de-France , France ",
            {"cv_location": "Paris", "zone": "Île-de-France"},
        ),
        ("", None),
        (" , ", None),
        (None, None),
    ],
)
def test_split_location(location, expected):
    assert split_location(location) == expected


# --- Values read in the archive -----------------------------------------------------


def test_find_github_returns_the_first_github_url(profile):
    profile["identity"]["websites"].append(
        {"label": field("OTHER"), "url": field("https://github.com/camille-martin")}
    )
    assert find_github(profile) == "https://github.com/camille-martin"


def test_find_github_ignores_other_websites(profile):
    assert find_github(profile) is None


@pytest.mark.parametrize(
    ("entry", "expected"),
    [
        (
            {"school": field("École Exemple"), "degree": field("Licence Statistiques")},
            "Licence Statistiques, École Exemple",
        ),
        ({"school": field("École Exemple"), "degree": field(None)}, "École Exemple"),
        ({"school": field(None), "degree": field("Licence")}, None),
    ],
)
def test_education_name(entry, expected):
    assert education_name(entry) == expected


# --- The messages -------------------------------------------------------------------


def test_questions_are_in_order_with_their_numbers(profile):
    questions = build_questions(profile)
    assert questions["intro"] == INTRO
    assert [(item["number"], item["key"]) for item in questions["questions"]] == [
        (1, "target_roles"),
        (2, "contract_types"),
        (3, "search_zones"),
        (4, "remote"),
        (5, "availability"),
        (6, "long_term_ambition"),
        (7, "not_wanted"),
        (8, "linkedin_url"),
        (9, "github_url"),
        (10, "education_fields"),
        (11, "style_sources"),
        (12, "misc"),
    ]


def test_every_message_shows_its_number_and_accepted_answers(profile):
    for item in build_questions(profile)["questions"]:
        assert item["text"].startswith(f"Question {item['number']}/12 : ")
        assert "\nRéponse attendue : " in item["text"]


def test_the_same_profile_always_gives_the_same_texts(profile):
    assert build_questions(profile) == build_questions(copy.deepcopy(profile))


def test_question_3_proposes_the_city_only(profile):
    profile["identity"]["location"]["value"] = "Paris, Île-de-France, France"
    question = by_key(build_questions(profile), "search_zones")[0]
    assert question["proposed"] == {"cv_location": "Paris", "zone": "Île-de-France"}
    assert "Zone 1 : Île-de-France, affichée « Paris » sur ton CV ?" in question["text"]
    assert "Une autre zone ?" in question["follow_up"]


def test_question_3_without_location_asks_for_a_zone(profile):
    profile["identity"]["location"]["value"] = None
    question = by_key(build_questions(profile), "search_zones")[0]
    assert question["proposed"] is None
    assert question["text"].startswith("Question 3/12 : Où cherches-tu ?\n")


@pytest.mark.parametrize("key", ["linkedin_url", "github_url", "education_fields"])
def test_questions_that_can_be_hidden_say_so(profile, key):
    for question in by_key(build_questions(profile), key):
        assert "`passer` ou `ne pas afficher`" in question["text"]


def test_question_9_proposes_the_github_url_found(profile):
    profile["identity"]["websites"].append(
        {"label": field("OTHER"), "url": field("https://github.com/camille-martin")}
    )
    question = by_key(build_questions(profile), "github_url")[0]
    assert question["proposed"] == "https://github.com/camille-martin"
    assert "J'ai trouvé https://github.com/camille-martin" in question["text"]


def test_question_10_is_asked_once_per_education_entry(profile):
    second = copy.deepcopy(profile["education"][0])
    second["school"]["value"] = "Université Exemple"
    second["degree"]["value"] = None
    profile["education"].append(second)
    questions = by_key(build_questions(profile), "education_fields")
    assert [item["number"] for item in questions] == [10, 10]
    assert [item["education"] for item in questions] == [
        "Licence Statistiques, École Exemple",
        "Université Exemple",
    ]
    assert [item["school"] for item in questions] == [
        "École Exemple",
        "Université Exemple",
    ]
    assert by_key(build_questions(profile), "misc")[0]["number"] == 12


def test_without_education_there_are_11_questions(profile):
    profile["education"] = []
    questions = build_questions(profile)["questions"]
    assert by_key({"questions": questions}, "education_fields") == []
    assert [item["number"] for item in questions][-2:] == [10, 11]
    assert all("/11 : " in item["text"] for item in questions)
