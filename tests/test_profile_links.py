"""Tests for the links found in the archive (issue #124). All data is fictional."""

import json
import zipfile

import pytest

from job_application_agent.archive import read_archive
from job_application_agent.profile_data import build_profile_data
from job_application_agent.profile_links import find_github, own_linkedin

CAMILLE = "https://www.linkedin.com/in/camille-martin"
OTHER = "https://www.linkedin.com/in/kumquat-contact"


def sent(own: str = CAMILLE, other: str = OTHER) -> dict[str, str]:
    return {
        "Direction": "OUTGOING",
        "inviterProfileUrl": own,
        "inviteeProfileUrl": other,
    }


def received(own: str = CAMILLE, other: str = OTHER) -> dict[str, str]:
    return {
        "Direction": "INCOMING",
        "inviterProfileUrl": other,
        "inviteeProfileUrl": own,
    }


def profile(websites: tuple = (), projects: tuple = ()) -> dict:
    """A profile structure with these websites and (url, description) projects."""
    return {
        "identity": {"websites": [{"url": {"value": url}} for url in websites]},
        "projects": [
            {"url": {"value": url}, "description": {"value": text}}
            for url, text in projects
        ],
    }


# --- LinkedIn -----------------------------------------------------------------


@pytest.mark.parametrize(
    "rows",
    [
        [sent()],
        [received()],
        [sent(), received(other=f"{OTHER}-2")],
        # The same address, written in other ways.
        [
            sent(f"{CAMILLE}/"),
            received("http://fr.linkedin.com/in/Camille-Martin?trk=x"),
        ],
        # Rows that say nothing are ignored.
        [{"Direction": "", "inviterProfileUrl": OTHER}, sent(own=""), sent()],
    ],
)
def test_the_direction_gives_the_address_of_the_user(rows):
    assert own_linkedin(rows).lower() == CAMILLE


@pytest.mark.parametrize(
    "rows",
    [
        [],
        [sent(), sent(own=f"{CAMILLE}-2")],
        [sent(own="https://example.com/in/camille")],
        [{"Direction": "OTHER", "inviterProfileUrl": CAMILLE}],
    ],
)
def test_no_address_is_proposed_when_it_is_not_certain(rows):
    assert own_linkedin(rows) is None


def test_nothing_about_the_other_people_is_kept(tmp_path):
    zip_path = tmp_path / "export.zip"
    header = "From,To,Sent At,Message,Direction,inviterProfileUrl,inviteeProfileUrl"
    rows = [
        f"Camille Martin,KUMQUAT-NOM,1/2/26,KUMQUAT-MESSAGE,OUTGOING,{CAMILLE},{OTHER}",
        f"KUMQUAT-NOM,Camille Martin,1/3/26,,INCOMING,{OTHER},{CAMILLE}",
    ]
    with zipfile.ZipFile(zip_path, "w") as archive:
        archive.writestr("Invitations.csv", "\n".join([header, *rows]))
    data = build_profile_data(read_archive(zip_path))
    assert data["identity"]["linkedin_url"]["value"] == CAMILLE
    assert data["identity"]["linkedin_url"]["source"]["file"] == "Invitations.csv"
    assert "kumquat" not in json.dumps(data).lower()


# --- GitHub -------------------------------------------------------------------


@pytest.mark.parametrize(
    "found",
    [
        profile(websites=("https://github.com/camille-martin",)),
        profile(websites=("https://github.com/camille-martin/ventes",)),
        profile(projects=(("https://github.com/camille-martin/ventes", None),)),
        profile(projects=((None, "Le code : github.com/camille-martin/ventes."),)),
        profile(websites=("https://camille-martin.github.io/index.html",)),
        # The same account, twice.
        profile(
            projects=(
                (None, "Code : https://github.com/camille-martin/a"),
                (None, "Code : https://www.github.com/Camille-Martin/b"),
            )
        ),
        # The first place that names an account decides.
        profile(
            websites=("https://github.com/camille-martin",),
            projects=((None, "Avec https://github.com/equipe-exemple/outil"),),
        ),
        # A page of GitHub is not an account.
        profile(
            projects=((None, "github.com/features/actions, github.com/camille-martin"),)
        ),
    ],
)
def test_the_github_account_is_found(found):
    assert find_github(found) == "https://github.com/camille-martin"


@pytest.mark.parametrize(
    "found",
    [
        {},
        profile(websites=("https://camille.example.com",)),
        profile(projects=((None, "Déployé avec GitHub Actions."),)),
        profile(websites=("https://gist.github.com/camille-martin",)),
        profile(websites=("https://notgithub.com/camille-martin",)),
        # Two accounts in the same place: the user answers, even when another
        # place names only one.
        profile(
            websites=("https://camille-martin.github.io",),
            projects=(
                (None, "https://github.com/camille-martin/a"),
                (None, "https://github.com/equipe-exemple/b"),
            ),
        ),
    ],
)
def test_no_github_account_is_proposed_when_in_doubt(found):
    assert find_github(found) is None
