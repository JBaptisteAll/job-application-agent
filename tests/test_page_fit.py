"""Tests for the one-page CV (issue #28). Every value is fictional."""

from datetime import date

import pytest

from job_application_agent.page_fit import (
    ended_long_ago,
    fit_on_one_page,
    shorter_versions,
    texts_to_shorten,
)

TODAY = date(2026, 12, 16)
FACTS = {
    "experience": {"matching": ["data", "stage", "ancien"]},
    "business": {"experience": None},
}


def experience(identifier: str, points: int, end: str = "2020-06") -> dict:
    return {
        "id": identifier,
        "intitule": f"Poste {identifier}",
        "entreprise": identifier.upper(),
        "fin": end,
        "points": [f"{identifier}{n}" for n in range(1, points + 1)],
    }


def content() -> dict:
    return {
        "certifications": "Certification Exemple (Exemple)",
        "competences": [{"categorie": f"C{n}", "liste": "SQL"} for n in range(1, 6)],
        "divers": [{"libelle": "Bénévolat"}, {"libelle": "Concours"}],
        "projets": [{"nom": "P1"}, {"nom": "P2"}, {"nom": "P3"}],
        "experiences": [
            experience("data", 3),
            experience("stage", 2),
            experience("ancien", 2),
            experience("hotel", 2, "2015-06"),
            experience("vente", 2, "2012"),
        ],
    }


def versions_of(cv: dict | None = None, facts: dict = FACTS, cited=frozenset()):
    return shorter_versions(cv or content(), facts, set(cited), TODAY)


def removed(facts: dict = FACTS, cv: dict | None = None, cited=()) -> list[str]:
    return versions_of(cv, facts, cited)[-1][1]


def test_the_content_is_removed_in_the_agreed_order():
    assert removed() == [
        "ligne « Concours »",
        "ligne « Bénévolat »",
        "projet « P3 »",
        "point « vente2 » (VENTE)",
        "point « hotel2 » (HOTEL)",
        "expérience Poste vente chez VENTE, terminée il y a plus de 10 ans",
        "expérience Poste hotel chez HOTEL, terminée il y a plus de 10 ans",
        "point « data3 » (DATA)",
        "point « ancien2 » (ANCIEN)",
        "compétences « C5 »",
    ]


def test_the_first_version_is_the_full_cv_and_stays_unchanged():
    cv = content()
    versions = versions_of(cv)
    assert versions[0] == (cv, [])
    assert cv == content()


def test_an_experience_useful_to_the_offer_is_never_removed():
    facts = FACTS | {"business": {"experience": "vente"}}
    listed = removed(facts)
    # The one before it stays too: the timeline never gets a gap.
    assert not any(item.startswith("expérience") for item in listed)


def test_an_experience_cited_in_the_letter_is_never_removed():
    assert not any(item.startswith("expérience") for item in removed(cited=["vente"]))
    listed = removed(cited=["hotel"])
    assert [item for item in listed if item.startswith("expérience")] == [
        "expérience Poste vente chez VENTE, terminée il y a plus de 10 ans"
    ]


@pytest.mark.parametrize("facts", [FACTS, FACTS | {"experience": {"matching": []}}])
def test_every_experience_shown_keeps_a_point_and_the_certifications_stay(facts):
    for version, _ in versions_of(facts=facts):
        assert all(item["points"] for item in version["experiences"])
        assert version["certifications"] == "Certification Exemple (Exemple)"


@pytest.mark.parametrize(
    ("end", "expected"),
    [
        ("2016-11", True),
        ("2016-12", False),
        ("2015", True),
        ("2016", False),
        ("présent", False),
        (None, False),
    ],
)
def test_only_a_position_that_ended_more_than_ten_years_ago_is_old(end, expected):
    assert ended_long_ago(end, TODAY) is expected


def test_the_line_of_practices_stays():
    cv = content()
    cv["competences"][-1]["categorie"] = "Pratiques"
    assert removed(cv=cv)[-1] == "compétences « C4 »"


def test_without_a_field_the_most_recent_position_counts_as_related():
    facts = {"experience": {"matching": []}, "business": {"experience": None}}
    listed = removed(facts)
    assert "point « data3 » (DATA)" in listed
    assert "point « data2 » (DATA)" not in listed
    assert "point « stage2 » (STAGE)" in listed
    assert "point « stage1 » (STAGE)" not in listed


def test_the_only_experience_is_never_removed():
    cv = content() | {"experiences": [experience("vente", 1, "2012")]}
    assert not any(item.startswith("expérience") for item in removed(cv=cv))


@pytest.mark.parametrize("needed", range(11))
def test_the_longest_version_that_fits_is_kept(needed):
    versions = versions_of()
    calls = []

    def pages_of(cv: dict) -> int:
        calls.append(cv)
        index = [version for version, _ in versions].index(cv)
        return 1 if index >= needed else 2

    version, pages = fit_on_one_page(versions, pages_of)
    assert (version, pages) == (versions[needed], 1)
    assert len(calls) <= 5


def test_a_cv_that_never_fits_stays_whole():
    versions = versions_of()
    assert fit_on_one_page(versions, lambda cv: 3) == (versions[0], 3)


def test_only_the_texts_longer_than_their_lines_are_to_shorten():
    cv = content() | {
        "profil": "a" * 346,
        "projets": [
            {"id": "p1", "synthese": "b" * 230},
            {"id": "p2", "synthese": "c" * 300},
        ],
        "experiences": [experience("data", 1) | {"points": ["d" * 106, "court"]}],
    }
    assert texts_to_shorten(cv) == [
        "profile : 346 caractères, vise 345",
        "projects, p2 : 300 caractères, vise 230",
        f"experiences, data, « {'d' * 40}… » : 106 caractères, vise 105",
    ]
