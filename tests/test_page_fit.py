"""Tests for the one-page CV (issue #28). Every value is fictional."""

import pytest

from job_application_agent.page_fit import (
    fit_on_one_page,
    shorter_versions,
    texts_to_shorten,
)

FACTS = {
    "experience": {"matching": ["data", "stage", "ancien"]},
    "business": {"experience": None},
}


def experience(identifier: str, points: int) -> dict:
    return {
        "id": identifier,
        "intitule": f"Poste {identifier}",
        "entreprise": identifier.upper(),
        "points": [f"{identifier}{n}" for n in range(1, points + 1)],
    }


LONG_NAME = "Certification " + "x" * 70


def content() -> dict:
    return {
        "liste_certifications": ["Courte", LONG_NAME, "Autre"],
        "certifications": f"Courte, {LONG_NAME}, Autre",
        "competences": [{"categorie": f"C{n}", "liste": "SQL"} for n in range(1, 6)],
        "divers": [{"libelle": "Bénévolat"}, {"libelle": "Concours"}],
        "projets": [{"nom": "P1"}, {"nom": "P2"}, {"nom": "P3"}],
        "experiences": [
            experience("data", 3),
            experience("stage", 2),
            experience("ancien", 2),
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
        "certification « Autre »",
        "point « vente1 » (VENTE)",
        "point « hotel1 » (HOTEL)",
        "point « data3 » (DATA)",
        "expérience la plus ancienne, Poste vente chez VENTE, au profit de tes projets",
        "point « ancien2 » (ANCIEN)",
        "compétences « C5 »",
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
    listed = removed(facts)
    assert "point « data3 » (DATA)" in listed
    assert "point « data2 » (DATA)" not in listed
    assert "point « stage1 » (STAGE)" in listed


def test_the_only_experience_is_never_removed():
    cv = content() | {"experiences": [experience("hotel", 1)]}
    assert not any("la plus ancienne" in item for item in removed(cv=cv))


@pytest.mark.parametrize("needed", range(11))
def test_the_longest_version_that_fits_is_kept(needed):
    versions = shorter_versions(content(), FACTS)
    calls = []

    def pages_of(cv: dict) -> int:
        calls.append(cv)
        index = [version for version, _ in versions].index(cv)
        return 1 if index >= needed else 2

    version, pages = fit_on_one_page(versions, pages_of)
    assert (version, pages) == (versions[needed], 1)
    assert len(calls) <= 5


def test_a_cv_that_never_fits_stays_whole():
    versions = shorter_versions(content(), FACTS)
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
