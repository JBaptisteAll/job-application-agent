"""Tests for the paths of the personal files (issue #81)."""

from datetime import date
from pathlib import Path

import pytest

from job_application_agent import paths
from job_application_agent.paths import USER_DATA, application_folder

DAY = date(2026, 12, 8)


def every_personal_path() -> dict[str, Path]:
    """Every path constant of `paths.py`, except `USER_DATA` itself."""
    return {
        name: value
        for name, value in vars(paths).items()
        if isinstance(value, Path) and name != "USER_DATA"
    }


def test_every_personal_path_is_inside_user_data():
    found = every_personal_path()
    assert len(found) >= 10
    for name, path in found.items():
        assert path.parts[0] == USER_DATA.name, name


@pytest.mark.parametrize(
    ("company", "expected"),
    [
        ("Exemple SA", "exemple-sa_2026-12-08"),
        ("Leroy Merlin", "leroy-merlin_2026-12-08"),
        ("L'Oréal", "l-oreal_2026-12-08"),
        ("  Exemple SA  ", "exemple-sa_2026-12-08"),
        ("", "entreprise_2026-12-08"),
        (None, "entreprise_2026-12-08"),
    ],
)
def test_application_folder_name(tmp_path, company, expected):
    assert application_folder(company, DAY, root=tmp_path) == tmp_path / expected


def test_application_folder_never_replaces_another(tmp_path):
    first = application_folder("Exemple SA", DAY, root=tmp_path)
    first.mkdir()
    second = application_folder("Exemple SA", DAY, root=tmp_path)
    second.mkdir()
    third = application_folder("Exemple SA", DAY, root=tmp_path)
    assert [first.name, second.name, third.name] == [
        "exemple-sa_2026-12-08",
        "exemple-sa_2026-12-08_2",
        "exemple-sa_2026-12-08_3",
    ]


def test_application_folder_is_not_created(tmp_path):
    folder = application_folder("Exemple SA", DAY, root=tmp_path)
    assert not folder.exists()


def test_application_folders_sort_by_date(tmp_path):
    names = [
        application_folder("Exemple", date(2027, 1, 9), root=tmp_path).name,
        application_folder("Exemple", date(2026, 12, 8), root=tmp_path).name,
    ]
    assert sorted(names) == ["exemple_2026-12-08", "exemple_2027-01-09"]


def test_default_root_is_inside_user_data():
    assert application_folder("Exemple SA", DAY).parent == paths.APPLICATIONS_FOLDER
