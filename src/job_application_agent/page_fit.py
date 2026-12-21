"""Make the CV fit on one page (issue #28), without any AI call.

When the CV is too long, Python removes content, always in the same order,
and tells the user what it removed:

1. the miscellaneous lines, the last one first;
2. the projects beyond two, the last chosen first;
3. the certifications beyond one line, the last chosen first;
4. the points of the positions unrelated to the offer, from the oldest one;
5. the points of the related positions beyond two each;
6. the oldest experience, only when it is unrelated to the offer. A related
   experience is never removed, nor one in the middle of the timeline;
7. the points of the related positions beyond one each, except for the two most
   recent ones;
8. the skill lines beyond four, the last one first.

A position is related when the analysis found that it counts for the
experience asked, or that it is a business asset. When the offer names no
field, the most recent position counts as related.
"""

import copy
from collections.abc import Callable
from typing import Any

from job_application_agent.cv_content import LINE_LENGTH, MIN_PROJECTS, POINT_LENGTH

MIN_RELATED_BULLETS = 2
MIN_OLD_RELATED_BULLETS = 1
RECENT_RELATED = 2
MIN_SKILL_LINES = 4
# One line, with the title "Certifications : ".
CERTIFICATIONS_LINE = LINE_LENGTH - 17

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


def shorter_versions(content: dict[str, Any], facts: dict[str, Any]) -> list[Version]:
    """Every version of the CV, from the full one to the shortest."""
    current = copy.deepcopy(content)
    removed: list[str] = []
    versions: list[Version] = [(content, [])]

    def keep(message: str) -> None:
        removed.append(message)
        versions.append((copy.deepcopy(current), list(removed)))

    while current["divers"]:
        line = current["divers"].pop()
        keep(f"ligne « {line['libelle']} »")
    while len(current["projets"]) > MIN_PROJECTS:
        keep(f"projet « {current['projets'].pop()['nom']} »")
    names = list(current["liste_certifications"])
    while len(", ".join(names)) > CERTIFICATIONS_LINE and len(names) > 1:
        name = names.pop()
        current["certifications"] = ", ".join(names)
        keep(f"certification « {name} »")

    related = related_experiences(current, facts)

    def cut_points(items: list[dict[str, Any]], minimum: int) -> None:
        for item in reversed(items):
            while len(item["points"]) > minimum:
                point = item["points"].pop()
                keep(f"point « {point} » ({item['entreprise']})")

    # From the newest to the oldest, as on the CV.
    useful = [item for item in current["experiences"] if item["id"] in related]
    others = [item for item in current["experiences"] if item["id"] not in related]
    cut_points(others, 0)
    cut_points(useful, MIN_RELATED_BULLETS)
    if len(current["experiences"]) > 1 and current["experiences"][-1] in others:
        item = current["experiences"].pop()
        keep(
            f"expérience la plus ancienne, {item['intitule']} chez "
            f"{item['entreprise']}, au profit de tes projets"
        )
    cut_points(useful[RECENT_RELATED:], MIN_OLD_RELATED_BULLETS)
    while len(current["competences"]) > MIN_SKILL_LINES:
        keep(f"compétences « {current['competences'].pop()['categorie']} »")
    return versions


def texts_to_shorten(shortest: dict[str, Any]) -> list[str]:
    """The long texts that still fill the shortest version of the CV.

    Python never cuts a sentence: when removing content is not enough, the AI
    shortens these texts once, with the length to reach.
    """
    found = []

    def measure(where: str, text: str, limit: int) -> None:
        if len(text) > limit:
            found.append(f"{where} : {len(text)} caractères, vise {limit}")

    measure("profile", shortest["profil"], 3 * LINE_LENGTH)
    for item in shortest["projets"]:
        measure(f"projects, {item['id']}", item["synthese"], 2 * LINE_LENGTH)
    for item in shortest["experiences"]:
        for point in item["points"]:
            measure(
                f"experiences, {item['id']}, « {point[:40]}… »", point, POINT_LENGTH
            )
    for item in shortest["competences"]:
        measure(
            f"skills, « {item['categorie']} »",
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
