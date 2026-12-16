"""Make the CV fit on one page (issue #28), without any AI call.

When the CV is too long, Python removes content, always in the same order,
and tells the user what it removed:

1. the miscellaneous lines, the last one first;
2. the projects beyond two, the last chosen first;
3. bullet points: those of the positions unrelated to the offer, from the
   oldest one, then those of the related positions, down to two each;
4. as a last resort, the oldest experience, only when it is unrelated to the
   offer. A related experience is never removed, nor one in the middle of the
   timeline.

A position is related when the analysis found that it counts for the
experience asked, or that it is a business asset. When the offer names no
field, the most recent position counts as related.
"""

import copy
from collections.abc import Callable
from typing import Any

from job_application_agent.cv_content import MIN_PROJECTS

MIN_RELATED_BULLETS = 2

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
    related = related_experiences(current, facts)
    oldest_first = list(reversed(current["experiences"]))
    for is_related, minimum in ((False, 0), (True, MIN_RELATED_BULLETS)):
        for item in oldest_first:
            if (item["id"] in related) is not is_related:
                continue
            while len(item["points"]) > minimum:
                point = item["points"].pop()
                keep(f"point « {point} » ({item['entreprise']})")
    if len(current["experiences"]) > 1 and oldest_first[0]["id"] not in related:
        item = current["experiences"].pop()
        keep(
            f"expérience la plus ancienne, {item['intitule']} chez "
            f"{item['entreprise']}, au profit de tes projets"
        )
    return versions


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
