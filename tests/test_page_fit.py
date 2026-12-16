"""Tests for the one-page CV (issue #28). Every value is fictional."""

import pytest

from job_application_agent.page_fit import fit_on_one_page, shorter_versions

FACTS = {
    "experience": {"matching": ["data"]},
    "business": {"experience": None},
}


def experience(identifier: str, points: int) -> dict:
    return {
        "id": identifier,
        "intitule": f"Poste {identifier}",
        "entreprise": identifier.upper(),
        "points": [f"{identifier}{n}" for n in range(1, points + 1)],
    }


def content() -> dict:
    return {
        "divers": [{"libelle": "Bénévolat"}, {"libelle": "Concours"}],
        "projets": [{"nom": "P1"}, {"nom": "P2"}, {"nom": "P3"}],
        "experiences": [
            experience("data", 3),
            experience("hotel", 1),
            experience("vente", 1),
        ],
    }


def removed(facts: dict = FACTS, cv: dict | None = None) -> list[str]:
    return shorter_versions(cv or content(), facts)[-1][1]


def test_the_content_is_removed_in_the_agreed_order():
    assert removed() == [
        "ligne « Concours »",
        "ligne « Bénévolat »",
        "projet « P3 »",
        "point « vente1 » (VENTE)",
        "point « hotel1 » (HOTEL)",
        "point « data3 » (DATA)",
        "expérience la plus ancienne, Poste vente chez VENTE, au profit de tes projets",
    ]


def test_the_first_version_is_the_full_cv_and_stays_unchanged():
    cv = content()
    versions = shorter_versions(cv, FACTS)
    assert versions[0] == (cv, [])
    assert cv == content()


def test_an_experience_useful_to_the_offer_is_never_removed():
    facts = FACTS | {"business": {"experience": "vente"}}
    listed = removed(facts)
    assert not any("la plus ancienne" in item for item in listed)
    # Its only point stays as well.
    assert "point « vente1 » (VENTE)" not in listed


def test_without_a_field_the_most_recent_position_counts_as_related():
    facts = {"experience": {"matching": []}, "business": {"experience": None}}
    assert removed(facts) == removed()


def test_the_only_experience_is_never_removed():
    cv = content() | {"experiences": [experience("hotel", 1)]}
    assert not any("la plus ancienne" in item for item in removed(cv=cv))


@pytest.mark.parametrize("needed", range(8))
def test_the_longest_version_that_fits_is_kept(needed):
    versions = shorter_versions(content(), FACTS)
    calls = []

    def pages_of(cv: dict) -> int:
        calls.append(cv)
        index = [version for version, _ in versions].index(cv)
        return 1 if index >= needed else 2

    version, pages = fit_on_one_page(versions, pages_of)
    assert (version, pages) == (versions[needed], 1)
    assert len(calls) <= 4


def test_a_cv_that_never_fits_stays_whole():
    versions = shorter_versions(content(), FACTS)
    assert fit_on_one_page(versions, lambda cv: 3) == (versions[0], 3)
