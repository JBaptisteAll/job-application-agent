"""Find the LinkedIn and GitHub links of the user in the archive (issue #124).

The onboarding proposes these links, so that the user only confirms them.

- The LinkedIn address is on every row of `Invitations.csv`, next to the one
  of another person. `Direction` tells which one is the user's: the inviter of
  an invitation sent, the invitee of an invitation received. The addresses of
  the other people are never returned.
- The GitHub account is searched in three places: the websites of the profile,
  then the links and descriptions of the projects, then a website such as
  `name.github.io`, since this address holds the name of the account.
- A place that gives two different links gives none: a wrong link on a CV is
  worse than one more question.

No AI is called here.
"""

import re
from typing import Any

from job_application_agent.onboarding_answers import GITHUB_PREFIX, LINKEDIN_PREFIX

# The column that holds the address of the user, for each direction.
OWN_COLUMNS = {"OUTGOING": "inviterProfileUrl", "INCOMING": "inviteeProfileUrl"}

_LINKEDIN = re.compile(
    r"https?://(?:[a-z]{2,3}\.)?linkedin\.com/in/([^/?#\s]+)/?(?:[?#]\S*)?",
    re.IGNORECASE,
)
# Neither `gist.github.com` nor `notgithub.com`: they do not name an account.
_GITHUB = re.compile(
    r"(?<![\w.-])(?:www\.)?github\.com/([a-z0-9][a-z0-9-]*)", re.IGNORECASE
)
_GITHUB_PAGES = re.compile(
    r"(?<![\w.-])([a-z0-9][a-z0-9-]*)\.github\.io(?![\w-])", re.IGNORECASE
)

# Pages of GitHub itself, at the place of an account.
GITHUB_PAGES = {
    "about",
    "apps",
    "collections",
    "enterprise",
    "events",
    "explore",
    "features",
    "login",
    "marketplace",
    "orgs",
    "pricing",
    "search",
    "settings",
    "sponsors",
    "topics",
    "trending",
}


def distinct(names: list[str]) -> list[str]:
    """The names without duplicates: letter case makes no difference."""
    first_spelling: dict[str, str] = {}
    for name in names:
        first_spelling.setdefault(name.lower(), name)
    return list(first_spelling.values())


def own_linkedin(invitations: list[dict[str, str]]) -> str | None:
    """The LinkedIn address of the user, or `None` when it is not certain."""
    names = []
    for row in invitations:
        column = OWN_COLUMNS.get(row.get("Direction", "").strip().upper())
        match = _LINKEDIN.fullmatch(row.get(column, "").strip()) if column else None
        if match:
            names.append(match[1])
    found = distinct(names)
    return LINKEDIN_PREFIX + found[0] if len(found) == 1 else None


def text_of(entry: dict[str, Any], key: str) -> str:
    """One value of the profile structure, as a text."""
    value = (entry.get(key) or {}).get("value")
    return value if isinstance(value, str) else ""


def find_github(profile: dict[str, Any]) -> str | None:
    """The GitHub account named by the profile, or `None` when in doubt.

    The first place that names an account decides. `github.com/name/project`
    gives `https://github.com/name`.
    """
    websites = [
        text_of(site, "url") for site in profile.get("identity", {}).get("websites", [])
    ]
    projects = [
        text_of(project, key)
        for project in profile.get("projects") or []
        for key in ("url", "description")
    ]
    places = ((_GITHUB, websites), (_GITHUB, projects), (_GITHUB_PAGES, websites))
    for pattern, texts in places:
        names = [name for text in texts for name in pattern.findall(text)]
        found = distinct([name for name in names if name.lower() not in GITHUB_PAGES])
        if found:
            return GITHUB_PREFIX + found[0] if len(found) == 1 else None
    return None
