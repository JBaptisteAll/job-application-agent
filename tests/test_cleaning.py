"""Tests for the cleaning functions, with fictional values only."""

import pytest

from job_application_agent.cleaning import (
    clean_post,
    clean_text,
    parse_date,
    parse_websites,
    remove_tracking,
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Data &amp; BI", "Data & BI"),
        ("  Data   Analyst  ", "Data Analyst"),
        ("Data\u00a0Analyst", "Data Analyst"),
        ("Line one  \n  Line two", "Line one\nLine two"),
        ("", ""),
    ],
)
def test_clean_text(raw, expected):
    assert clean_text(raw) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Sep 2026", "2026-09"),
        ("sep 2026", "2026-09"),
        ("Sept. 2026", "2026-09"),
        ("15 Nov 2026", "2026-11-15"),
        ("1 Jan 2027", "2027-01-01"),
        ("2026", "2026"),
        ("2026-11-10 08:00:00", "2026-11-10"),
        ("  Mar 2025 ", "2025-03"),
    ],
)
def test_parse_date(raw, expected):
    assert parse_date(raw) == expected


def test_parse_date_gives_none_for_an_empty_value():
    # An empty end date means the position is still held.
    assert parse_date("") is None
    assert parse_date("   ") is None


def test_parse_date_keeps_an_unknown_format_unchanged():
    assert parse_date("Bientôt") == "Bientôt"
    assert parse_date("Abc 2026") == "Abc 2026"


def test_parse_websites_with_one_site():
    assert parse_websites("[PORTFOLIO:https://camille.example.com]") == [
        {"label": "PORTFOLIO", "url": "https://camille.example.com"}
    ]


def test_parse_websites_with_several_sites():
    raw = "[COMPANY:https://acme.example.com],[OTHER:https://blog.example.com/a?b=1]"
    assert parse_websites(raw) == [
        {"label": "COMPANY", "url": "https://acme.example.com"},
        {"label": "OTHER", "url": "https://blog.example.com/a?b=1"},
    ]


def test_parse_websites_removes_tracking_parameters():
    raw = (
        "[PORTFOLIO:https://camille.example.com/index.html"
        "?utm_source=linkedin&utm_medium=social&utm_campaign=profile_bio]"
    )
    assert parse_websites(raw) == [
        {"label": "PORTFOLIO", "url": "https://camille.example.com/index.html"}
    ]


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://example.com/?utm_source=a&lang=fr", "https://example.com/?lang=fr"),
        ("https://example.com/?lang=fr&UTM_Medium=b", "https://example.com/?lang=fr"),
        ("https://example.com/a#part", "https://example.com/a#part"),
        ("https://example.com/a?b=1&c=2", "https://example.com/a?b=1&c=2"),
    ],
)
def test_remove_tracking(url, expected):
    assert remove_tracking(url) == expected


def test_parse_websites_with_an_empty_value():
    assert parse_websites("") == []


def test_clean_post_repairs_line_breaks():
    raw = 'Premier paragraphe."\n"Deuxième &amp; dernier.'
    assert clean_post(raw) == "Premier paragraphe.\nDeuxième & dernier."


def test_clean_post_repairs_windows_line_breaks():
    assert clean_post('Un."\r\n"Deux.') == "Un.\nDeux."
