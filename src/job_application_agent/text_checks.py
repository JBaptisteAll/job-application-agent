"""Check the texts written by the AI: `uv run check-texts [--final]`.

The `/init-profil` skill asks the AI to write its texts in
`user_data/work/ai_texts.json` (titles, strengths, skill names, bullet points, project
summaries, translations). Before `write-profile` turns them into the three
profile files, this module checks their **form** (issue #26) and their
**facts** (issue #25, `fact_checks.py`), without any AI call.

Two levels of problems:

- **blocking**: a file that cannot be read, a wrong type (a list of bullet
  points that is not a list) or an identifier that does not exist in
  `user_data/work/profile_data.json`. `write-profile` would write a wrong file.
- **to review**: a missing text, 3 to 8 bullet points not respected, a
  summary over 150 words, or under 120 in both languages (issue #87), a skill name absent from the archive, a
  found skill that the archive text does not name (issue #75,
  `found_skills.py`), a stack tool that is not a skill of the profile. A summary shorter than 120
  words is only flagged when the archive text of the project has 120 words
  or more: a short source gives a short summary, and asking for more words
  would push the AI to fill it.
- **alerts**: a number that the source text does not hold, or that differs
  between an English text and its French version (`fact_checks.py`). The AI
  never fixes them: they are only listed for the user's review.

The style portrait (issue #76) is checked against
`user_data/work/style_sources.json`: it must exist when sources are ready,
hold 120 to 250 words in 5 fixed sections, and never copy 8 words in a row
from a post or a letter. It describes a style, never the content of the sources.

With `--update` (issue #24), the command checks the texts of
`/update-profil` instead: only the new experiences, projects and skills listed
in `user_data/work/update_changes.json` (a found skill only counts in a new
entry), and the suggestions written for the
descriptions that changed on LinkedIn (1 to 8 points, for the new facts
only; 120 to 150 words for a project summary; numbers checked against the
new text). The other entries are already
in the profile: their texts are never asked again.

The AI fixes the texts to review once. The second run, with `--final`, only
stops on blocking problems: the others are listed for the user's review, so
the skill never loops. Alerts never stop a run: they are listed whenever the
command succeeds. This command never changes a file.
"""

import argparse
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from job_application_agent.console import use_utf8_output
from job_application_agent.entries_writer import allowed_skills
from job_application_agent.fact_checks import check_facts
from job_application_agent.found_skills import sort_found_skills
from job_application_agent.labels import colon
from job_application_agent.language import Text, tr, use_interface_language
from job_application_agent.markers import is_empty
from job_application_agent.paths import (
    AI_TEXTS_PATH,
    ANSWERS_PATH,
    PROFILE_DATA_PATH,
    STYLE_SOURCES_PATH,
    UPDATE_CHANGES_PATH,
)
from job_application_agent.profile_writer import education_texts

MIN_BULLETS, MAX_BULLETS = 3, 8
# A suggestion only covers what changed in a description: one added sentence
# gives one point (issue #24).
MIN_SUGGESTED_BULLETS = 1
MIN_WORDS, MAX_WORDS = 120, 150
# The style portrait (issue #76): short enough to be read before each cover
# letter, long enough to describe tone, sentences, words and structure.
MIN_PORTRAIT_WORDS, MAX_PORTRAIT_WORDS = 120, 250
# The fixed sections of the portrait, each written `**<section>** :` at the
# start of a line, so that every aspect of the style is covered and the user
# can correct one section without rewriting the rest. The portrait is written in
# the interface language.
PORTRAIT_SECTIONS = [
    Text("Ton et registre", "Tone and register"),
    Text("Phrases et rythme", "Sentences and rhythm"),
    Text("Vocabulaire", "Vocabulary"),
    Text("Structure d'une lettre", "Structure of a letter"),
    Text("À éviter", "To avoid"),
]
# Words in a row taken from a source that count as a copied sentence.
COPIED_WORDS = 8

# The texts of `profil.md` that every profile needs.
MAIN_TEXTS = ["title_fr", "title_en", "strengths_fr", "strengths_en"]
# Every optional text field at the top level of `ai_texts.json`.
TOP_LEVEL_TEXTS = [*MAIN_TEXTS, "style_portrait"]

EXPERIENCE_TEXTS = ["title_en", "location_fr", "location_en"]
PROJECT_TEXTS = ["name_fr", "name_en", "summary_fr", "summary_en"]

# A word is a run of letters or digits, which may hold an apostrophe or a
# hyphen: "l'équipe" and "tableau-de-bord" count as one word, as in Word.
_WORD = re.compile(r"\w+(?:['’-]\w+)*")

FILE_LABEL = "ai_texts.json"


@dataclass(frozen=True)
class Problem:
    """A problem found in a text, located by its entry and its field."""

    where: str
    field: str
    message: str
    blocking: bool = False
    alert: bool = False

    def __str__(self) -> str:
        place = f"- {self.where} · {self.field}"
        return tr(f"{place} : {self.message}", f"{place}: {self.message}")


def count_words(text: str) -> int:
    """`"L'équipe suit 12 indicateurs."` gives 4."""
    return len(_WORD.findall(text))


def is_missing(value: Any) -> bool:
    """A missing, empty or blank text."""
    return not isinstance(value, str) or not value.strip()


# --- Blocking problems: types and identifiers ---------------------------------


TEXT = Text("texte", "text")
TEXT_LIST = Text("liste de textes", "list of texts")
LIST = Text("liste", "list")
OBJECT = Text("objet", "object")
INDEXED = Text("objet indexé par identifiant", "object indexed by identifier")


def wrong_type(where: str, field: str, expected: Text | str) -> Problem:
    message = tr(
        f"type invalide (attendu : {expected})", f"wrong type (expected: {expected})"
    )
    return Problem(where, field, message, True)


def check_optional_text(
    texts: dict[str, Any], keys: list[str], where: str
) -> list[Problem]:
    """Each key is absent, `null` or a text."""
    return [
        wrong_type(where, key, TEXT)
        for key in keys
        if texts.get(key) is not None and not isinstance(texts[key], str)
    ]


def check_text_list(value: Any, where: str, field: str) -> list[Problem]:
    """A value that is absent, `null` or a list of texts."""
    if value is None:
        return []
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        return [wrong_type(where, field, TEXT_LIST)]
    return []


def check_skills_structure(skills: Any) -> list[Problem]:
    if skills is None:
        return []
    if not isinstance(skills, list):
        return [wrong_type(FILE_LABEL, "skills", LIST)]
    problems = []
    for number, skill in enumerate(skills, start=1):
        where = f"skills[{number}]"
        if not isinstance(skill, dict):
            problems.append(wrong_type(where, "skills", OBJECT))
            continue
        if not isinstance(skill.get("name"), str):
            problems.append(wrong_type(where, "name", TEXT))
        problems += check_optional_text(skill, ["name_fr", "name_en"], where)
        if skill.get("featured") is not None and not isinstance(
            skill["featured"], bool
        ):
            problems.append(
                wrong_type(where, "featured", tr("true ou false", "true or false"))
            )
        problems += check_text_list(skill.get("merged"), where, "merged")
    return problems


EDUCATION_TEXTS = ["degree_fr", "degree_en", "field_fr", "field_en"]


def check_education_structure(profile: dict[str, Any], education: Any) -> list[Problem]:
    """A list of objects, each one named by a school and a degree of the archive."""
    if education is None:
        return []
    if not isinstance(education, list):
        return [wrong_type(FILE_LABEL, "education", LIST)]
    known = [
        (item["school"]["value"], item["degree"]["value"])
        for item in profile["education"]
    ]
    problems = []
    for number, texts in enumerate(education, start=1):
        where = f"education[{number}]"
        if not isinstance(texts, dict):
            problems.append(wrong_type(where, "education", OBJECT))
            continue
        problems += check_optional_text(texts, EDUCATION_TEXTS, where)
        if (texts.get("school"), texts.get("degree")) not in known:
            message = tr(
                "« school » et « degree » doivent être copiés de l'archive",
                '"school" and "degree" must be copied from the archive',
            )
            problems.append(Problem(where, "school", message, True))
    return problems


def check_bullets_structure(bullets: Any, where: str) -> list[Problem]:
    if bullets is None:
        return []
    if not isinstance(bullets, list):
        return [wrong_type(where, "bullets", LIST)]
    problems = []
    for number, bullet in enumerate(bullets, start=1):
        if not isinstance(bullet, dict):
            problems.append(
                wrong_type(
                    where, f"b{number}", tr("objet fr / en", "object with fr and en")
                )
            )
        else:
            problems += check_optional_text(
                bullet, ["fr", "en"], f"{where} · b{number}"
            )
    return problems


def check_entries_structure(
    entries: Any, known_ids: list[str], field: str, keys: list[str]
) -> list[Problem]:
    """The experiences or projects: an object whose keys are known identifiers."""
    if entries is None:
        return []
    if not isinstance(entries, dict):
        return [wrong_type(FILE_LABEL, field, INDEXED)]
    problems = []
    for entry_id, texts in entries.items():
        if entry_id not in known_ids:
            problems.append(
                Problem(
                    entry_id,
                    field,
                    tr(
                        "identifiant inconnu dans profile_data.json",
                        "identifier unknown in profile_data.json",
                    ),
                    True,
                )
            )
            continue
        if not isinstance(texts, dict):
            problems.append(wrong_type(entry_id, field, OBJECT))
            continue
        problems += check_optional_text(texts, keys, entry_id)
        if field == "experiences":
            problems += check_bullets_structure(texts.get("bullets"), entry_id)
        else:
            problems += check_text_list(texts.get("stack"), entry_id, "stack")
    return problems


def check_found_skills_structure(found: Any, entry_ids: list[str]) -> list[Problem]:
    """`found_skills`: objects with a name and the entries that name it."""
    if found is None:
        return []
    if not isinstance(found, list):
        return [wrong_type(FILE_LABEL, "found_skills", LIST)]
    problems = []
    for number, skill in enumerate(found, start=1):
        where = f"found_skills[{number}]"
        if not isinstance(skill, dict):
            problems.append(wrong_type(where, "found_skills", OBJECT))
            continue
        if not isinstance(skill.get("name"), str):
            problems.append(wrong_type(where, "name", TEXT))
        problems += check_optional_text(skill, ["name_fr", "name_en"], where)
        found_in = skill.get("found_in")
        if not isinstance(found_in, list) or not all(
            isinstance(v, str) for v in found_in
        ):
            problems.append(wrong_type(where, "found_in", TEXT_LIST))
            continue
        problems += [
            Problem(
                where,
                "found_in",
                tr(
                    f"identifiant inconnu : « {entry_id} »",
                    f'unknown identifier: "{entry_id}"',
                ),
                True,
            )
            for entry_id in found_in
            if entry_id not in entry_ids
        ]
    return problems


def check_structure(profile: dict[str, Any], ai: dict[str, Any]) -> list[Problem]:
    """Every blocking problem: wrong types and unknown identifiers."""
    experience_ids = [item["id"] for item in profile["experiences"]]
    project_ids = [item["id"] for item in profile["projects"]]
    return [
        *check_optional_text(ai, TOP_LEVEL_TEXTS, FILE_LABEL),
        *check_text_list(ai.get("misc_fr"), FILE_LABEL, "misc_fr"),
        *check_text_list(ai.get("misc_en"), FILE_LABEL, "misc_en"),
        *check_skills_structure(ai.get("skills")),
        *check_education_structure(profile, ai.get("education")),
        *check_found_skills_structure(
            ai.get("found_skills"), [*experience_ids, *project_ids]
        ),
        *check_entries_structure(
            ai.get("experiences"), experience_ids, "experiences", EXPERIENCE_TEXTS
        ),
        *check_entries_structure(
            ai.get("projects"), project_ids, "projects", PROJECT_TEXTS
        ),
    ]


# --- Problems to review: missing texts and quantities --------------------------


def missing(where: str, field: str) -> Problem:
    return Problem(where, field, tr("texte manquant", "missing text"))


def check_main_texts(ai: dict[str, Any]) -> list[Problem]:
    return [missing(FILE_LABEL, key) for key in MAIN_TEXTS if is_missing(ai.get(key))]


def check_education(
    profile: dict[str, Any], ai: dict[str, Any], answers: dict[str, Any]
) -> list[Problem]:
    """Each degree and field of study has two versions, and one is the original.

    A degree is an official name: a translation never replaces it (issue #136).
    """
    fields = {
        entry["school"]: entry["field"]
        for entry in answers.get("education_fields") or []
        if isinstance(entry, dict)
    }
    problems = []
    for item in profile["education"]:
        school, texts = item["school"]["value"], education_texts(item, ai)
        originals = {"degree": item["degree"]["value"], "field": fields.get(school)}
        for key, original in originals.items():
            if not isinstance(original, str) or is_empty(original):
                continue
            versions = [texts.get(f"{key}_{language}") for language in ("fr", "en")]
            where = str(school)
            problems += [
                missing(where, f"{key}_{language}")
                for language, version in zip(("fr", "en"), versions, strict=True)
                if is_missing(version)
            ]
            if not any(map(is_missing, versions)) and original not in versions:
                message = tr(
                    f"une des deux versions doit être « {original} », sans changement",
                    f'one of the two versions must be "{original}", unchanged',
                )
                problems.append(Problem(where, key, message))
    return problems


def check_skills(profile: dict[str, Any], ai: dict[str, Any]) -> list[Problem]:
    """Skill names come from the archive, and no archive skill is forgotten."""
    archive = {item["value"] for item in profile["skills"] if item["value"]}
    problems = []
    named: set[str] = set()
    for number, skill in enumerate(ai.get("skills") or [], start=1):
        where = f"skills[{number}]"
        for name in [skill["name"], *(skill.get("merged") or [])]:
            if name in archive:
                named.add(name)
            else:
                problems.append(
                    Problem(
                        where,
                        "name",
                        tr(
                            f"« {name} » absent de l'archive, ignoré",
                            f'"{name}" is not in the archive, ignored',
                        ),
                    )
                )
        if is_missing(skill.get("name_en")):
            problems.append(missing(where, "name_en"))
    for name in sorted(archive - named):
        message = tr(
            f"« {name} » de l'archive oublié", f'"{name}" of the archive forgotten'
        )
        problems.append(Problem("skills", "name", message))
    return problems


def check_found_skills(
    profile: dict[str, Any], ai: dict[str, Any], ids: list[str] | None = None
) -> list[Problem]:
    """Found skills that the archive texts do not name, and missing names."""
    found = sort_found_skills(profile, ai, ids)
    problems = [Problem(where, "name", message) for where, message in found.rejected]
    problems += [
        missing(
            tr(f"found_skills « {skill['name']} »", f'found_skills "{skill["name"]}"'),
            "name_en",
        )
        for skill in found.kept
        if is_missing(skill["name_en"])
    ]
    return problems


NO_DESCRIPTION = Text(
    "retire les points : ce poste n'a pas de description dans l'archive",
    "remove the points: this position has no description in the archive",
)


def out_of_range(count: int, low: int, high: int, unit: Text) -> str:
    """`"2 points (attendu 3 à 8)"`."""
    return tr(
        f"{count} {unit} (attendu {low} à {high})",
        f"{count} {unit} (expected {low} to {high})",
    )


POINTS = Text("points", "points")
WORDS = Text("mots", "words")


def check_experiences(profile: dict[str, Any], ai: dict[str, Any]) -> list[Problem]:
    """Each experience gets its title and location, and 3 to 8 points.

    An experience with no text in the archive still gets an English title and
    a short location, taken from the archive (issue #122). It gets no point:
    the user describes it, and asking for one would push the AI to invent.
    """
    all_texts = ai.get("experiences") or {}
    problems = []
    for item in profile["experiences"]:
        described = bool(item["description"]["value"])
        keys = ["title_en"] if described or item["title"]["value"] else []
        if item["location"]["value"]:
            keys += ["location_fr", "location_en"]
        entry_id = item["id"]
        texts = all_texts.get(entry_id)
        if texts is None:
            if keys:
                problems.append(missing(entry_id, "experiences"))
            continue
        problems += [
            missing(entry_id, key) for key in keys if is_missing(texts.get(key))
        ]
        bullets = texts.get("bullets") or []
        if not described:
            if bullets:
                problems.append(Problem(entry_id, "bullets", str(NO_DESCRIPTION)))
            continue
        if not MIN_BULLETS <= len(bullets) <= MAX_BULLETS:
            problems.append(
                Problem(
                    entry_id,
                    "bullets",
                    out_of_range(len(bullets), MIN_BULLETS, MAX_BULLETS, POINTS),
                )
            )
        for number, bullet in enumerate(bullets, start=1):
            for language in ("fr", "en"):
                if is_missing(bullet.get(language)):
                    problems.append(missing(entry_id, f"b{number} {language.upper()}"))
    return problems


SHORT_SUMMARY_ADVICE = Text(
    "ajoute un fait de la description pas encore utilisé, dans les deux "
    "langues, ou laisse le résumé tel quel s'il n'en reste aucun",
    "add a fact of the description not used yet, in both languages, or leave "
    "the summary as it is when none is left",
)


def check_summaries(
    entry_id: str, texts: dict[str, Any], source_words: int
) -> list[Problem]:
    """The French and English summaries of a project: 120 to 150 words.

    A summary longer than 150 words is always flagged. A shorter one only
    when both languages are short (issue #87): when one version reaches 120
    words, the gap comes from the language, not from missing facts, and a
    fact can only be added to both versions at once. Asking for more words
    then pushed the AI to fill. A short summary is also fine when the
    archive text itself has fewer than 120 words.
    """
    fields = ("summary_fr", "summary_en")
    present = {field: texts.get(field) for field in fields}
    counts = {
        field: count_words(text)
        for field, text in present.items()
        if not is_missing(text)
    }
    both_short = (
        source_words >= MIN_WORDS
        and bool(counts)
        and all(words < MIN_WORDS for words in counts.values())
    )
    problems = []
    for field in fields:
        if field not in counts:
            problems.append(missing(entry_id, field))
            continue
        words = counts[field]
        expected = out_of_range(words, MIN_WORDS, MAX_WORDS, WORDS)
        if words > MAX_WORDS:
            problems.append(Problem(entry_id, field, expected))
        elif words < MIN_WORDS and both_short:
            advice = f"{expected}{colon()}{SHORT_SUMMARY_ADVICE}"
            problems.append(Problem(entry_id, field, advice))
    return problems


def check_projects(profile: dict[str, Any], ai: dict[str, Any]) -> list[Problem]:
    """Each project with a text in the archive gets its names and summaries.

    An empty stack is not flagged: a description that names no tool gives no
    stack, and asking for one would push the AI to fill it with methods.
    """
    all_texts = ai.get("projects") or {}
    allowed = allowed_skills(profile, ai)
    problems = []
    for item in profile["projects"]:
        if not item["description"]["value"]:
            continue
        entry_id = item["id"]
        texts = all_texts.get(entry_id)
        if texts is None:
            problems.append(missing(entry_id, "projects"))
            continue
        problems += [
            missing(entry_id, key)
            for key in ("name_fr", "name_en")
            if is_missing(texts.get(key))
        ]
        for tool in texts.get("stack") or []:
            if tool.lower() not in allowed:
                problems.append(
                    Problem(
                        entry_id,
                        "stack",
                        tr(
                            f"« {tool} » n'est pas une compétence du profil, retiré",
                            f'"{tool}" is not a skill of the profile, removed',
                        ),
                    )
                )
        source_words = count_words(item["description"]["value"])
        problems += check_summaries(entry_id, texts, source_words)
    return problems


def word_runs(text: str, size: int = COPIED_WORDS) -> dict[tuple[str, ...], str]:
    """Every run of `size` words of `text`, lowercased, with its original text."""
    matches = list(_WORD.finditer(text))
    runs = {}
    for start in range(len(matches) - size + 1):
        words = matches[start : start + size]
        key = tuple(match.group().lower() for match in words)
        runs.setdefault(key, text[words[0].start() : words[-1].end()])
    return runs


def source_texts(style: dict[str, Any]) -> list[str]:
    """The texts of the posts and letters of `style_sources.json`."""
    return [
        item["text"]
        for key in ("posts", "letters")
        for item in style.get(key) or []
        if isinstance(item, dict) and isinstance(item.get("text"), str)
    ]


def check_style_portrait(ai: dict[str, Any], style: dict[str, Any]) -> list[Problem]:
    """The portrait of section 12 against the sources it was written from.

    No `style_sources.json` (the user answered `aucun`) or no source ready:
    nothing to check. Otherwise the portrait must exist, hold its 5
    sections and 120 to 250 words, and copy no run of 8 words from a source.
    """
    if not style.get("ready"):
        return []
    portrait = ai.get("style_portrait")
    if is_missing(portrait):
        return [missing(FILE_LABEL, "style_portrait")]
    problems = []
    absent = [
        section
        for section in map(str, PORTRAIT_SECTIONS)
        if not re.search(
            rf"^\W*\*\*{re.escape(section)}\*\*", portrait, re.MULTILINE | re.IGNORECASE
        )
    ]
    if absent:
        problems.append(
            Problem(
                FILE_LABEL,
                "style_portrait",
                tr("rubrique(s) manquante(s) : ", "missing section(s): ")
                + ", ".join(f"**{section}**" for section in absent),
            )
        )
    words = count_words(portrait)
    if not MIN_PORTRAIT_WORDS <= words <= MAX_PORTRAIT_WORDS:
        problems.append(
            Problem(
                FILE_LABEL,
                "style_portrait",
                out_of_range(words, MIN_PORTRAIT_WORDS, MAX_PORTRAIT_WORDS, WORDS),
            )
        )
    copied = {}
    for text in source_texts(style):
        copied.update(word_runs(text))
    for run, original in word_runs(portrait).items():
        if run in copied:
            problems.append(
                Problem(
                    FILE_LABEL,
                    "style_portrait",
                    tr(
                        f"reprend mot pour mot une source (« {original} ») : "
                        "décris le style, sans citer les textes",
                        f'copies a source word for word ("{original}"): describe '
                        "the style, without quoting the texts",
                    ),
                )
            )
            break
    return problems


def check_texts(
    profile: dict[str, Any],
    ai: dict[str, Any],
    style: dict[str, Any] | None = None,
    answers: dict[str, Any] | None = None,
) -> list[Problem]:
    """Every problem of `ai_texts.json`.

    The other checks read the texts as their types say, so they only run
    when there is no blocking problem.
    """
    blocking = check_structure(profile, ai)
    if blocking:
        return blocking
    return [
        *check_main_texts(ai),
        *check_education(profile, ai, answers or {}),
        *check_skills(profile, ai),
        *check_found_skills(profile, ai),
        *check_experiences(profile, ai),
        *check_projects(profile, ai),
        *check_style_portrait(ai, style or {}),
        *(Problem(*fact, alert=True) for fact in check_facts(profile, ai)),
    ]


# --- Update mode (`--update`, issue #24) ---------------------------------------


def only(entries: list[dict[str, Any]], ids: list[str]) -> list[dict[str, Any]]:
    return [item for item in entries if item.get("id") in ids]


def check_suggestions_structure(
    suggestions: Any, expected: dict[str, str]
) -> list[Problem]:
    """`suggestions`: an object indexed by the identifiers of changed entries."""
    if suggestions is None:
        return []
    if not isinstance(suggestions, dict):
        return [wrong_type(FILE_LABEL, "suggestions", INDEXED)]
    problems = []
    for entry_id, texts in suggestions.items():
        if entry_id not in expected:
            problems.append(
                Problem(
                    entry_id,
                    "suggestions",
                    tr(
                        "aucune description modifiée pour cet identifiant",
                        "no changed description for this identifier",
                    ),
                    True,
                )
            )
        elif not isinstance(texts, dict):
            problems.append(wrong_type(entry_id, "suggestions", OBJECT))
        elif expected[entry_id] == "experiences":
            problems += check_bullets_structure(texts.get("bullets"), entry_id)
        else:
            problems += check_optional_text(
                texts, ["summary_fr", "summary_en"], entry_id
            )
    return problems


def check_suggestions(
    profile: dict[str, Any], suggestions: dict[str, Any], expected: dict[str, str]
) -> list[Problem]:
    """Each changed description gets 1 to 8 points, or a 120 to 150 word summary.

    Points only cover the facts that are new in the description, so one
    added sentence gives one point. A project summary is one text: it is
    written again in full.
    """
    problems = []
    descriptions = {
        item["id"]: item["description"]["value"]
        for section in ("experiences", "projects")
        for item in profile[section]
    }
    for entry_id, section in expected.items():
        where = f"{entry_id} (suggestion)"
        texts = suggestions.get(entry_id)
        if texts is None:
            problems.append(missing(where, "suggestions"))
            continue
        if section == "projects":
            words = count_words(descriptions.get(entry_id) or "")
            problems += check_summaries(where, texts, words)
            continue
        bullets = texts.get("bullets") or []
        if not MIN_SUGGESTED_BULLETS <= len(bullets) <= MAX_BULLETS:
            problems.append(
                Problem(
                    where,
                    "bullets",
                    out_of_range(
                        len(bullets), MIN_SUGGESTED_BULLETS, MAX_BULLETS, POINTS
                    ),
                )
            )
        for number, bullet in enumerate(bullets, start=1):
            for language in ("fr", "en"):
                if is_missing(bullet.get(language)):
                    problems.append(missing(where, f"b{number} {language.upper()}"))
    return problems


def check_update_texts(
    profile: dict[str, Any], ai: dict[str, Any], plan: dict[str, Any]
) -> list[Problem]:
    """Every problem of the texts written by `/update-profil`.

    `profile` is the data of the new archive, `plan` the content of
    `update_changes.json`. Only the new entries and the suggestions are
    checked: the texts of `profil.md` (title, strengths) are not asked.
    """
    expected = {
        item["id"]: item["section"]
        for item in plan.get("suggestions") or []
        if isinstance(item, dict) and item.get("id")
    }
    blocking = [
        *check_structure(profile, ai),
        *check_suggestions_structure(ai.get("suggestions"), expected),
    ]
    if blocking:
        return blocking

    new_skills = set(plan.get("new_skills") or [])
    new_entries = {
        **profile,
        "experiences": only(profile["experiences"], plan.get("new_experiences") or []),
        "projects": only(profile["projects"], plan.get("new_projects") or []),
    }
    skills_only = {
        **profile,
        "skills": [item for item in profile["skills"] if item["value"] in new_skills],
    }
    suggestions = ai.get("suggestions") or {}
    suggested = {
        **profile,
        "experiences": only(profile["experiences"], list(expected)),
        "projects": only(profile["projects"], list(expected)),
    }
    suggestion_facts = check_facts(
        suggested,
        {
            "experiences": {
                k: v for k, v in suggestions.items() if expected.get(k) == "experiences"
            },
            "projects": {
                k: v for k, v in suggestions.items() if expected.get(k) == "projects"
            },
        },
    )
    return [
        *check_skills(skills_only, ai),
        *check_found_skills(
            profile,
            ai,
            [*(plan.get("new_experiences") or []), *(plan.get("new_projects") or [])],
        ),
        *check_experiences(new_entries, ai),
        *check_projects(new_entries, ai),
        *check_suggestions(profile, suggestions, expected),
        *(Problem(*fact, alert=True) for fact in check_facts(new_entries, ai)),
        *(
            Problem(f"{fact[0]} (suggestion)", *fact[1:], alert=True)
            for fact in suggestion_facts
        ),
    ]


# --- Command ------------------------------------------------------------------


class ReadError(Exception):
    """A work file that cannot be read, shown to the user as a plain message."""


def read_json(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ReadError(
            tr(
                f"Fichier introuvable : {path.as_posix()}",
                f"File not found: {path.as_posix()}",
            )
        ) from None
    except json.JSONDecodeError:
        data = None
    if not isinstance(data, dict):
        raise ReadError(
            tr(
                f"Ce fichier n'est pas un objet JSON valide : {path.as_posix()}",
                f"This file is not a valid JSON object: {path.as_posix()}",
            )
        )
    return data


def read_optional(path: Path) -> dict[str, Any]:
    """A work file that only serves one check. Absent or unreadable: no check, such
    as the sources of the style portrait, since `style-sources` never blocks."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


ALERTS_TITLE = Text(
    "Chiffres à vérifier à la relecture (absents de l'archive ou différents "
    "entre FR et EN) :",
    "Figures to check during the review (not in the archive, or different "
    "between FR and EN):",
)


def report(title: Text | str, problems: list[Problem]) -> str:
    return "\n".join([str(title), *(str(problem) for problem in problems)])


def main(argv: list[str] | None = None) -> int:
    """Run the command and return its exit code (0 on success, 1 otherwise)."""
    use_utf8_output()
    use_interface_language()
    parser = argparse.ArgumentParser(
        prog="check-texts",
        description=tr(
            "Vérifie la forme et les faits des textes écrits par l'IA avant "
            "l'écriture du profil.",
            "Checks the form and the facts of the texts written by the AI before "
            "the profile is written.",
        ),
    )
    parser.add_argument(
        "--final",
        action="store_true",
        help=tr(
            "ne s'arrête que sur les problèmes bloquants et liste les autres pour "
            "la relecture",
            "only stops on blocking problems and lists the others for the review",
        ),
    )
    parser.add_argument(
        "--update",
        action="store_true",
        help=tr(
            "vérifie seulement les textes de /update-profil (nouvelles entrées et "
            "suggestions)",
            "only checks the texts of /update-profil (new entries and suggestions)",
        ),
    )
    args = parser.parse_args(argv)

    try:
        profile = read_json(PROFILE_DATA_PATH)
        ai = read_json(AI_TEXTS_PATH)
        plan = read_json(UPDATE_CHANGES_PATH) if args.update else {}
    except ReadError as error:
        print(tr(f"Bloquant : {error}", f"Blocking: {error}"), file=sys.stderr)
        return 1

    if args.update:
        problems = check_update_texts(profile, ai, plan)
    else:
        problems = check_texts(
            profile, ai, read_optional(STYLE_SOURCES_PATH), read_optional(ANSWERS_PATH)
        )
    next_step = "update-profil --apply" if args.update else "write-profile"
    blocking = [problem for problem in problems if problem.blocking]
    alerts = [problem for problem in problems if problem.alert]
    to_review = [p for p in problems if not p.blocking and not p.alert]
    if blocking:
        print(
            report(
                tr(
                    f"Bloquant, à corriger avant {next_step} :",
                    f"Blocking, to fix before {next_step}:",
                ),
                blocking,
            ),
            file=sys.stderr,
        )
        return 1
    if to_review and not args.final:
        print(
            report(
                tr(
                    "Textes à reprendre (une seule fois) :", "Texts to fix (once only):"
                ),
                to_review,
            ),
            file=sys.stderr,
        )
        return 1
    if to_review:
        title = tr(
            "Textes vérifiés. À relire dans les fichiers :",
            "Texts checked. To review in the files:",
        )
        print(report(title, to_review))
    if alerts:
        print(report(ALERTS_TITLE, alerts))
    if not to_review and not alerts:
        print(tr("Textes vérifiés : aucun problème.", "Texts checked: no problem."))
    return 0


if __name__ == "__main__":
    sys.exit(main())
