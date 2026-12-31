"""Skills found in the archive texts of experiences and projects (issue #75).

A LinkedIn text often names a tool that is not in `Skills.csv`: "pipeline
built with PySpark" while PySpark was never added as a skill. Without this
module, that tool would be missing from the CV, the score of #29 and the
missing skills radar of #72.

The AI lists these skills in `user_data/work/ai_texts.json`, under
`found_skills`:

    "found_skills": [
      {"name": "PySpark", "name_fr": "PySpark", "name_en": "PySpark",
       "found_in": ["exemple-sa-2024-03", "suivi-des-ventes"]}
    ]

The AI only proposes. Python keeps a found skill only for the entries whose
archive text (title and description) holds its name **as a whole word**,
case ignored: "R" is not found inside "Recherche", "C++" is found in
"en C++ et". An entry that does not hold the name is removed from
`found_in`; a skill left with no entry is rejected. A skill that is already
in `Skills.csv`, or that is the French or English name the AI gave to one
of its skills (`Statistics` for `Statistiques`), is ignored without a
message: it is already in the profile.

Rejections are listed by `check-texts`, never blocking. A found skill is
never featured: the user features it in `profil.md` if they want.
"""

import re
from dataclasses import dataclass, field
from typing import Any

from job_application_agent.language import tr


@dataclass
class FoundSkills:
    """The found skills kept, and the reasons of each rejection."""

    kept: list[dict[str, Any]] = field(default_factory=list)
    # (where, message): read by `check-texts` as problems to review.
    rejected: list[tuple[str, str]] = field(default_factory=list)


def mentions(name: str, text: str | None) -> bool:
    """`name` appears in `text` as a whole word, case ignored.

    The name may hold signs (`C++`, `Node.js`, `.NET`): it only must not be
    glued to a letter or a digit on either side.
    """
    if not text or not name.strip():
        return False
    pattern = rf"(?<!\w){re.escape(name.strip())}(?!\w)"
    return re.search(pattern, text, re.IGNORECASE) is not None


def entry_texts(
    profile: dict[str, Any], ids: list[str] | None = None
) -> dict[str, str]:
    """The archive text of each experience and project: title and description.

    With `ids`, only these entries can hold a found skill (the new entries
    of `/update-profil`).
    """
    texts = {}
    for section in ("experiences", "projects"):
        for item in profile[section]:
            if ids is not None and item["id"] not in ids:
                continue
            parts = [item["title"]["value"], item["description"]["value"]]
            texts[item["id"]] = "\n".join(part for part in parts if part)
    return texts


def known_names(profile: dict[str, Any], ai: dict[str, Any]) -> set[str]:
    """The skills already in the profile, in lowercase.

    The archive names, and the names the AI gave them in `skills`: French,
    English and merged names.
    """
    names = {item["value"] for item in profile["skills"] if item["value"]}
    for skill in ai.get("skills") or []:
        if not isinstance(skill, dict) or skill.get("name") not in names:
            continue
        aliases = [skill.get("name_fr"), skill.get("name_en")]
        aliases += skill.get("merged") or []
        names.update(alias for alias in aliases if isinstance(alias, str))
    return {name.strip().lower() for name in names if name.strip()}


def sort_found_skills(
    profile: dict[str, Any], ai: dict[str, Any], ids: list[str] | None = None
) -> FoundSkills:
    """Keep the found skills that the archive texts really name.

    The types of `found_skills` are checked before (`check-texts`, blocking
    problems): this function reads them as they should be. Two objects with
    the same name (case ignored) become one, with the entries of both.
    """
    texts = entry_texts(profile, ids)
    archive = known_names(profile, ai)
    result = FoundSkills()
    by_name: dict[str, dict[str, Any]] = {}
    for number, skill in enumerate(ai.get("found_skills") or [], start=1):
        where = f"found_skills[{number}]"
        name = skill["name"].strip()
        if name.lower() in archive:
            continue
        found_in = []
        for entry_id in skill.get("found_in") or []:
            if entry_id not in texts:
                message = tr(
                    f"« {entry_id} » n'est pas une nouvelle entrée, retiré",
                    f'"{entry_id}" is not a new entry, removed',
                )
                result.rejected.append((where, message))
            elif mentions(name, texts[entry_id]):
                found_in.append(entry_id)
            else:
                message = tr(
                    f"« {name} » absent du texte de {entry_id}, retiré",
                    f'"{name}" is not in the text of {entry_id}, removed',
                )
                result.rejected.append((where, message))
        if not found_in:
            message = tr(
                f"« {name} » absent des textes de l'archive, ignoré",
                f'"{name}" is not in the texts of the archive, ignored',
            )
            result.rejected.append((where, message))
            continue
        known = by_name.get(name.lower())
        if known:
            known["found_in"] += [i for i in found_in if i not in known["found_in"]]
            continue
        kept = {
            "name": name,
            "name_fr": skill.get("name_fr") or name,
            "name_en": skill.get("name_en"),
            "found_in": found_in,
        }
        by_name[name.lower()] = kept
        result.kept.append(kept)
    return result
