"""Tests for the reading of `robots.txt` (issue #29). Every site is fictional."""

import pytest

from job_application_agent.robots import is_allowed

ROBOTS = """\
# Fictional site
User-agent: other-bot
User-agent: another-bot
Disallow: /

User-agent: *
Disallow: /compte   # private
Disallow: /*?tri=
Disallow: /*.pdf$
Disallow: /offres/
Allow: /offres/data
Disallow:
Sitemap: https://example.com/sitemap.xml
"""


@pytest.mark.parametrize(
    ("path", "allowed"),
    [
        ("", True),
        ("/emploi/1", True),
        ("/compte/1", False),
        ("/emploi?tri=date", False),
        ("/emploi?page=2", True),
        ("/a/b.pdf", False),
        ("/a/b.pdf.html", True),
        ("/offres/vente", False),
        # The longest rule wins.
        ("/offres/data-analyst", True),
    ],
)
def test_rules_of_every_program(path, allowed):
    assert is_allowed(ROBOTS, "my-agent", f"https://example.com{path}") is allowed


def test_a_named_group_replaces_the_general_one():
    robots = ROBOTS + "\nUser-agent: My-Agent\nDisallow: /emploi\n"
    assert not is_allowed(robots, "my-agent", "https://example.com/emploi/1")
    assert is_allowed(robots, "my-agent", "https://example.com/compte")
    assert not is_allowed(robots, "another-bot", "https://example.com/a")


@pytest.mark.parametrize("robots", ["", "<html>Page</html>", "Disallow: /"])
def test_a_file_with_no_rule_forbids_nothing(robots):
    assert is_allowed(robots, "my-agent", "https://example.com/emploi")


def test_allow_wins_a_tie_and_accents_are_compared():
    robots = "User-agent: *\nDisallow: /a\nAllow: /a\nDisallow: /m%C3%A9tier\n"
    assert is_allowed(robots, "my-agent", "https://example.com/a")
    assert not is_allowed(robots, "my-agent", "https://example.com/métier/1")
