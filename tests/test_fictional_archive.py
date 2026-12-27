"""Tests for the fictional LinkedIn export of Camille Exemple (issue #33)."""

import json
import re
import shutil
import zipfile
from pathlib import Path

import pytest

from job_application_agent import init_profile
from job_application_agent.archive import read_archive
from job_application_agent.cleaning import clean_post
from job_application_agent.fictional_archive import (
    ARCHIVE_NAME,
    SOURCE_PATH,
    csv_text,
    main,
)
from job_application_agent.onboarding_questions import build_questions
from job_application_agent.paths import (
    ARCHIVE_CONTACT_PATH,
    ARCHIVE_FOLDER,
    PROFIL_PATH,
    PROFILE_DATA_PATH,
    USER_DATA,
)
from job_application_agent.style_sources import select_posts

ROOT = Path(__file__).parents[1]
WITNESS = "kumquat"
ZIP_PATH = ARCHIVE_FOLDER / ARCHIVE_NAME


@pytest.fixture
def clone(tmp_path, monkeypatch):
    """Run each test from a folder like a fresh clone."""
    (tmp_path / SOURCE_PATH).parent.mkdir()
    shutil.copy(ROOT / SOURCE_PATH, tmp_path / SOURCE_PATH)
    (tmp_path / ARCHIVE_FOLDER).mkdir(parents=True)
    monkeypatch.chdir(tmp_path)
    return tmp_path


@pytest.fixture
def profile(clone):
    """The profile that `init-profil` reads in the fictional export."""
    assert main([]) == 0
    assert init_profile.main([]) == 0
    return json.loads(PROFILE_DATA_PATH.read_text(encoding="utf-8"))


# --- The command ------------------------------------------------------------


def test_creates_the_zip_where_init_profil_looks(clone, capsys):
    assert main([]) == 0
    assert ZIP_PATH.is_file()
    assert "Camille Exemple" in capsys.readouterr().out
    assert init_profile.find_latest_archive(ARCHIVE_FOLDER) == ZIP_PATH


def test_the_same_text_gives_the_same_zip(clone):
    main([])
    first = ZIP_PATH.read_bytes()
    assert main([]) == 0
    assert ZIP_PATH.read_bytes() == first


@pytest.mark.parametrize(
    "personal",
    [
        PROFIL_PATH,
        ARCHIVE_FOLDER / "Complete_LinkedInDataExport_11-16-2026.zip",
        ARCHIVE_FOLDER / "2026-08-30" / "export.zip",
    ],
)
def test_never_joins_the_data_of_a_real_user(clone, capsys, personal):
    personal.parent.mkdir(parents=True, exist_ok=True)
    personal.write_text("real data", encoding="utf-8")
    assert main([]) == 1
    assert not ZIP_PATH.exists()
    assert personal.read_text(encoding="utf-8") == "real data"
    assert personal.as_posix() in capsys.readouterr().err


def test_another_folder_is_possible_with_a_real_profile(clone):
    PROFIL_PATH.write_text("real data", encoding="utf-8")
    assert main(["essai"]) == 0
    assert (clone / "essai" / ARCHIVE_NAME).is_file()
    assert not ZIP_PATH.exists()


def test_a_folder_of_the_exports_is_protected_too(clone):
    PROFIL_PATH.write_text("real data", encoding="utf-8")
    assert main([str(ARCHIVE_FOLDER / "essai")]) == 1


def test_out_of_the_repository_the_message_is_clear(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert main([]) == 1
    assert "racine du dépôt" in capsys.readouterr().err


def test_an_unreadable_source_is_reported(clone, capsys):
    SOURCE_PATH.write_text("[[", encoding="utf-8")
    assert main([]) == 1
    assert "Fichier illisible" in capsys.readouterr().err


def test_csv_text_keeps_every_column_and_the_notes():
    rows = [{"A": "1"}, {"A": "2", "B": 'é, "x"'}]
    assert csv_text(rows, "Note") == 'Notes:\nNote\n\nA,B\n1,\n2,"é, ""x"""\n'


# --- The witness word -------------------------------------------------------


def test_each_place_has_its_own_witness_word():
    text = (ROOT / SOURCE_PATH).read_text(encoding="utf-8")
    values = [line for line in text.splitlines() if not line.startswith("#")]
    words = re.findall(r"KUMQUAT-[A-Z-]+", "\n".join(values))
    assert len(words) == len(set(words)) >= 15


def test_the_witness_word_is_in_the_private_files(clone):
    main([])
    with zipfile.ZipFile(ZIP_PATH) as archive:
        for name in ["messages.csv", "SearchQueries.csv", "Logins.csv"]:
            assert WITNESS in archive.read(name).decode("utf-8").lower()


def test_the_witness_word_never_reaches_a_work_file(profile):
    written = [path for path in (USER_DATA / "work").rglob("*") if path.is_file()]
    assert len(written) >= 3
    for path in written:
        assert WITNESS not in path.read_text(encoding="utf-8").lower(), path


# --- The traps --------------------------------------------------------------


def test_the_identity_is_clean(profile):
    identity = profile["identity"]
    assert identity["last_name"]["value"] == "Exemple"
    assert identity["headline"]["value"] == "Data Analyst | SQL, Python & Power BI"
    assert identity["websites"][0]["url"]["value"] == "https://example.com/camille"


def test_the_onboarding_proposes_the_two_links(profile):
    proposed = {
        question["key"]: question.get("proposed")
        for question in build_questions(profile)["questions"]
    }
    assert proposed["linkedin_url"] == (
        "https://www.linkedin.com/in/camille-exemple-fictive"
    )
    assert proposed["github_url"] == "https://github.com/camille-exemple-fictive"


def test_only_the_primary_email_and_both_phones_are_kept_apart(profile):
    contact = ARCHIVE_CONTACT_PATH.read_text(encoding="utf-8")
    assert "camille.exemple@example.com" in contact
    assert "+33 6 39 98 00 01" in contact
    assert "0639980001" in contact
    assert "39 98" not in json.dumps(profile)


def test_the_positions(profile):
    positions = {
        item["id"]: (item["end"]["value"], bool(item["description"]["value"]))
        for item in profile["experiences"]
    }
    assert positions == {
        "exemple-distribution-2024-01": ("2026-06", True),
        "exemple-logistique-2022-09": ("2023-12", False),
        "hotel-exemple-2019-05": ("2021-08", True),
        "boulangerie-exemple-2014-06": ("2015-08", True),
    }


def test_the_education_has_no_start_date(profile):
    (education,) = profile["education"]
    assert education["start"]["value"] is None
    assert education["end"]["value"] == "2022"


def test_the_projects_and_the_tool_missing_from_the_skills(profile):
    assert [item["id"] for item in profile["projects"]] == [
        "suivi-des-ventes",
        "qualite-de-l-air-a-lyon",
        "departs-des-abonnes-d-une-salle-de-sport",
    ]
    skills = [skill["value"] for skill in profile["skills"]]
    assert {"Python", "Python (langage de programmation)"} <= set(skills)
    assert "Looker Studio" in profile["projects"][1]["description"]["value"]
    assert "Looker Studio" not in skills


def test_the_skills_hold_those_of_the_fictional_profile(profile):
    expected = json.loads((ROOT / "evaluation/profile.json").read_text("utf-8"))
    skills = {skill["value"] for skill in profile["skills"]}
    assert {skill["skill_fr"] for skill in expected["skills"]} <= skills


def test_the_recommendation_only_gives_its_status(profile):
    assert profile["references_on_request"]["value"] is True


def test_the_posts_have_their_line_breaks_back(clone):
    main([])
    shares = read_archive(ZIP_PATH)["Shares"]
    posts = select_posts(shares)
    assert [post["date"] for post in posts] == [
        "2026-05-12",
        "2025-11-20",
        "2025-03-18",
    ]
    assert '"' not in clean_post(shares[0]["ShareCommentary"])
    assert "#data" not in posts[0]["text"]
