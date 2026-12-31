"""Make the CV fit on one page (issue #28), without any AI call.

When the CV is too long, Python removes content, always in the same order,
and tells the user what it removed:

1. the miscellaneous lines, the last one first;
2. the projects beyond two, the last chosen first;
3. the points of the positions unrelated to the offer beyond one each, from the
   oldest one;
4. the positions that ended more than ten years ago, from the oldest one. A
   position related to the offer or cited in the letter is never removed, nor
   one in the middle of the timeline;
5. the points of the related positions beyond two each;
6. the points of the related positions beyond one each, except for the two most
   recent ones;
7. the lines of tools beyond four skill lines, the last one first. The line of
   practices stays, since the offer asks for them.

Each position shown keeps at least one point (issue #98), and the
certifications stay: they are shown only when the offer names their tool.

A position is related when the analysis found that it counts for the
experience asked, or that it is a business asset. When the offer names no
field, the most recent position counts as related.
"""

import copy
import re
from collections.abc import Callable
from datetime import date
from typing import Any

from job_application_agent.cv_content import (
    LINE_LENGTH,
    MIN_PROJECTS,
    POINT_LENGTH,
    PRACTICES,
)
from job_application_agent.language import tr

MIN_RELATED_BULLETS = 2
MIN_BULLETS = 1
RECENT_RELATED = 2
MIN_SKILL_LINES = 4
# A position can leave the CV once it ended more than this number of years ago.
OLD_YEARS = 10

# A shorter CV, and the texts of everything removed to get there.
Version = tuple[dict[str, Any], list[str]]


def related_experiences(content: dict[str, Any], facts: dict[str, Any]) -> set[str]:
    """The identifiers of the positions that serve this offer."""
    related = set(facts["experience"]["matching"] or [])
    if facts["business"]["experience"]:
        related.add(facts["business"]["experience"])
    if not related and content["experiences"]:
        related.add(content["experiences"][0]["id"])
    return related


def ended_long_ago(end: str | None, today: date) -> bool:
    """Whether a position ended more than `OLD_YEARS` years ago.

    `end` is `YYYY-MM`, or `YYYY`, which counts as December: with a doubt, the
    position stays. So does a current position, or one without an end date.
    """
    found = re.fullmatch(r"(\d{4})(?:-(\d{2}))?", end or "")
    if not found:
        return False
    year, month = int(found[1]), int(found[2] or 12)
    return (year, month) < (today.year - OLD_YEARS, today.month)


def shorter_versions(
    content: dict[str, Any], facts: dict[str, Any], cited: set[str], today: date
) -> list[Version]:
    """Every version of the CV, from the full one to the shortest.

    `cited` holds the identifiers of the positions that the letter names.
    """
    current = copy.deepcopy(content)
    removed: list[str] = []
    versions: list[Version] = [(content, [])]

    def keep(message: str) -> None:
        removed.append(message)
        versions.append((copy.deepcopy(current), list(removed)))

    while current["divers"]:
        line = current["divers"].pop()
        keep(tr(f"ligne « {line['libelle']} »", f'line "{line["libelle"]}"'))
    while len(current["projets"]) > MIN_PROJECTS:
        name = current["projets"].pop()["nom"]
        keep(tr(f"projet « {name} »", f'project "{name}"'))

    related = related_experiences(current, facts)

    def cut_points(items: list[dict[str, Any]], minimum: int) -> None:
        for item in reversed(items):
            while len(item["points"]) > minimum:
                point = item["points"].pop()
                keep(
                    tr(
                        f"point « {point} » ({item['entreprise']})",
                        f'point "{point}" ({item["entreprise"]})',
                    )
                )

    # From the newest to the oldest, as on the CV.
    useful = [item for item in current["experiences"] if item["id"] in related]
    others = [item for item in current["experiences"] if item["id"] not in related]
    cut_points(others, MIN_BULLETS)
    while len(current["experiences"]) > 1:
        oldest = current["experiences"][-1]
        if oldest["id"] in related | cited or not ended_long_ago(oldest["fin"], today):
            break
        current["experiences"].pop()
        keep(
            tr(
                f"expérience {oldest['intitule']} chez {oldest['entreprise']}, terminée "
                f"il y a plus de {OLD_YEARS} ans",
                f"position {oldest['intitule']} at {oldest['entreprise']}, ended more "
                f"than {OLD_YEARS} years ago",
            )
        )
    cut_points(useful, MIN_RELATED_BULLETS)
    cut_points(useful[RECENT_RELATED:], MIN_BULLETS)
    skills = current["competences"]
    while len(skills) > MIN_SKILL_LINES:
        practices = skills[-1]["categorie"] in PRACTICES.values()
        name = skills.pop(-2 if practices else -1)["categorie"]
        keep(tr(f"compétences « {name} »", f'skills "{name}"'))
    return versions


def _too_long(where: str, text: str, limit: int) -> list[str]:
    if len(text) <= limit:
        return []
    return [
        tr(
            f"{where} : {len(text)} caractères, vise {limit}",
            f"{where}: {len(text)} characters, aim at {limit}",
        )
    ]


def points_to_shorten(content: dict[str, Any]) -> list[str]:
    """The points that take a second line, often for a few words.

    When Python had to remove content, the AI shortens them once: each line won
    keeps something useful on the page.
    """
    return [
        line
        for item in content["experiences"]
        for point in item["points"]
        for line in _too_long(
            tr(
                f"experiences, {item['id']}, « {point[:40]}… »",
                f'experiences, {item["id"]}, "{point[:40]}…"',
            ),
            point,
            POINT_LENGTH,
        )
    ]


def texts_to_shorten(shortest: dict[str, Any]) -> list[str]:
    """The long texts that still fill the shortest version of the CV.

    Python never cuts a sentence: when removing content is not enough, the AI
    shortens these texts once, with the length to reach.
    """
    found = _too_long("profile", shortest["profil"], 3 * LINE_LENGTH)
    for item in shortest["projets"]:
        found += _too_long(f"projects, {item['id']}", item["synthese"], 2 * LINE_LENGTH)
    found += points_to_shorten(shortest)
    for item in shortest["competences"]:
        found += _too_long(
            tr(f"skills, « {item['categorie']} »", f'skills, "{item["categorie"]}"'),
            f"{item['categorie']} : {item['liste']}",
            LINE_LENGTH,
        )
    return found


def fit_on_one_page(
    versions: list[Version], pages_of: Callable[[dict[str, Any]], int]
) -> tuple[Version, int]:
    """The longest version that fits on one page, and its number of pages.

    Each version is shorter than the one before, so a binary search finds it
    with a few conversions. When none fits, the **full** CV is kept: cutting
    everything without reaching one page would only lose content.
    """
    pages = pages_of(versions[0][0])
    if pages <= 1:
        return versions[0], pages
    low, high = 1, len(versions)
    while low < high:
        middle = (low + high) // 2
        if pages_of(versions[middle][0]) <= 1:
            high = middle
        else:
            low = middle + 1
    return (versions[low], 1) if low < len(versions) else (versions[0], pages)
