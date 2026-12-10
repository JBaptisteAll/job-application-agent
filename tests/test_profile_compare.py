"""Tests for the comparison of two archives (issue #24). Every value is fictional."""

import copy
import json
from pathlib import Path

import pytest

from job_application_agent.profile_compare import (
    CHANGED,
    MISSING,
    NEW,
    compare_profiles,
)

FIXTURES = Path(__file__).parent / "fixtures"


def item(value, file="Fichier.csv", column="Colonne"):
    """A value with its source, as built by `profile_data`."""
    return {"value": value, "source": {"file": file, "column": column}}


@pytest.fixture
def old():
    return json.loads(
        (FIXTURES / "profile_data_fictif.json").read_text(encoding="utf-8")
    )


@pytest.fixture
def new(old):
    return copy.deepcopy(old)


def kinds(changes):
    return [(change.section, change.kind, change.label) for change in changes]


def test_same_archive_gives_no_change(old, new):
    assert compare_profiles(old, new) == []


def test_archive_date_is_not_a_change(old, new):
    new["archive_date"] = "2027-04-01"
    assert compare_profiles(old, new) == []


# Experiences and projects: matched by their identifier.


def test_new_experience(old, new):
    entry = copy.deepcopy(new["experiences"][0])
    entry["id"] = "autre-sa-2027-03"
    entry["company"] = item("Autre SA")
    new["experiences"].insert(0, entry)
    changes = compare_profiles(old, new)
    assert kinds(changes) == [("experiences", NEW, "autre-sa-2027-03")]
    assert changes[0].entry is entry


def test_missing_experience_is_listed(old, new):
    removed = new["experiences"].pop(0)
    changes = compare_profiles(old, new)
    assert kinds(changes) == [("experiences", MISSING, removed["id"])]
    assert changes[0].entry == removed


def test_end_of_a_position_is_a_changed_value(old, new):
    new["experiences"][0]["end"] = item("2027-03")
    [change] = compare_profiles(old, new)
    assert (change.kind, change.field) == (CHANGED, "end")
    assert change.before == old["experiences"][0]["end"]["value"]
    assert change.after == "2027-03"


def test_changed_description_gives_before_and_after(old, new):
    new["experiences"][0]["description"] = item("Nouvelle description, avec 3 KPI.")
    [change] = compare_profiles(old, new)
    assert (change.section, change.field) == ("experiences", "description")
    assert change.before == old["experiences"][0]["description"]["value"]
    assert change.after == "Nouvelle description, avec 3 KPI."
    assert change.entry is new["experiences"][0]


def test_spaces_and_line_breaks_are_not_a_change(old, new):
    text = old["projects"][0]["description"]["value"]
    new["projects"][0]["description"] = item("  " + text.replace(" ", " \n ") + " ")
    assert compare_profiles(old, new) == []


def test_renamed_project_is_missing_then_new(old, new):
    new["projects"][0]["id"] = "suivi-des-ventes-2"
    changes = compare_profiles(old, new)
    assert kinds(changes) == [
        ("projects", NEW, "suivi-des-ventes-2"),
        ("projects", MISSING, "suivi-des-ventes"),
    ]


# Skills: matched by name, without case.


def test_new_and_missing_skills(old, new):
    removed = new["skills"].pop(0)
    new["skills"].append(item("dbt", "Skills.csv", "Name"))
    changes = compare_profiles(old, new)
    assert kinds(changes) == [
        ("skills", NEW, "dbt"),
        ("skills", MISSING, removed["value"]),
    ]


def test_skill_case_is_not_a_change(old, new):
    for skill in new["skills"]:
        skill["value"] = skill["value"].upper()
    assert compare_profiles(old, new) == []


def test_empty_skill_name_is_ignored(old, new):
    new["skills"].append(item(""))
    assert compare_profiles(old, new) == []


# Other sections: matched by a few fields.


def test_new_certification(old, new):
    new["certifications"].append(
        {
            "name": item("Azure Fundamentals"),
            "authority": item("Microsoft"),
            "url": item(None),
            "start": item("2027-02"),
            "end": item(None),
        }
    )
    assert kinds(compare_profiles(old, new)) == [
        ("certifications", NEW, "Azure Fundamentals — Microsoft")
    ]


def test_certification_name_case_is_not_a_change(old, new):
    certification = new["certifications"][0]
    certification["name"] = item(certification["name"]["value"].lower())
    assert compare_profiles(old, new) == []


def test_changed_language_level(old, new):
    new["languages"][1]["proficiency"] = item("Full professional proficiency")
    [change] = compare_profiles(old, new)
    assert (change.section, change.kind, change.field) == (
        "languages",
        CHANGED,
        "proficiency",
    )


def test_two_entries_with_the_same_key_are_both_kept(old, new):
    new["languages"].append(copy.deepcopy(new["languages"][0]))
    changes = compare_profiles(old, new)
    assert kinds(changes) == [("languages", NEW, old["languages"][0]["name"]["value"])]


# Identity and single values.


def test_changed_email(old, new):
    new["identity"]["email"] = item("nouvelle.adresse@example.com")
    [change] = compare_profiles(old, new)
    assert (change.section, change.label) == ("identity", "email")
    assert change.after == "nouvelle.adresse@example.com"


def test_new_phone_changes_the_phone_list(old, new):
    new["identity"]["phones"].append(item("+33 6 11 11 11 11"))
    [change] = compare_profiles(old, new)
    assert change.field == "phones"
    assert change.after[-1] == "+33 6 11 11 11 11"


def test_changed_summary_and_references(old, new):
    new["summary"] = item("Un tout autre résumé.")
    new["references_on_request"] = item(False)
    changes = compare_profiles(old, new)
    assert kinds(changes) == [
        ("summary", CHANGED, "summary"),
        ("references_on_request", CHANGED, "references_on_request"),
    ]


def test_missing_section_in_one_archive(old, new):
    del new["volunteering"]
    assert kinds(compare_profiles(old, new)) == [
        ("volunteering", MISSING, "Association Exemple — 2025-09")
    ]


def test_changes_follow_the_order_of_profil_md(old, new):
    new["projects"][0]["url"] = item("https://example.com/projet")
    new["skills"].append(item("dbt"))
    new["identity"]["email"] = item("autre@example.com")
    sections = [change.section for change in compare_profiles(old, new)]
    assert sections == ["identity", "skills", "projects"]
