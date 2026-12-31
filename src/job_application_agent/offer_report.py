"""Write the full analysis of an offer in `analyse.md` (issue #101).

The screen shows a short analysis, to decide quickly. This file is the complete
one, to read again later: before an interview, or by the coach (#71, #72). It is
Markdown, like the other files of the user, and holds a part for their notes.

Everything comes from `analysis.json`: the facts read in the offer, the score,
and what Python found in the profile when the offer was analysed
(`evidence`). No AI is called here, and nothing is guessed: the report never
says whether the user should apply.

The user may write in the file. Their notes are kept each time it is updated.
When they changed something else, the file is left as it is and the next
version is written beside it: `analyse_v2.md`.

A report keeps the language of its analysis (#55): when the user changes the one
of the interface later, the file is updated without mixing both.
"""

import hashlib
import re
from datetime import date
from pathlib import Path
from typing import Any

from job_application_agent.labels import PRESENT, PRESENT_TEXT, choice_name, colon
from job_application_agent.language import (
    ENGLISH,
    Text,
    current_language,
    in_language,
    tr,
)
from job_application_agent.offer_facts import STOP_REASONS
from job_application_agent.paths import OFFER_NAME, REPORT_STEM
from job_application_agent.profile_reader import normalized
from job_application_agent.scoring import (
    COMPONENTS,
    LEVELS,
    OUTSIDE_SCORE,
    asked_skills,
    duration,
    months_of,
    profile_skills,
    proof_entries,
)

DECISIONS = {"apply": Text("postuler", "apply"), "discard": Text("écarter", "discard")}
# Why an offer is discarded, for the coach (#71).
DISCARD_REASONS = {
    "skills": Text("compétences", "skills"),
    "seniority": Text("niveau demandé", "level asked"),
    "location": Text("hors zone", "outside the areas"),
    "contract": Text("contrat", "contract"),
    "company": Text("entreprise", "company"),
    "other": Text("autre", "other"),
}
SCORE_MEANING = Text(
    "Elle compare ton profil avec ce que l'offre demande. Ce n'est pas ta chance "
    "d'être pris : personne ne connaît les autres candidats.",
    "It compares your profile with what the offer asks for. It is not your chance "
    "of being hired: nobody knows the other applicants.",
)
NOTES_TITLE = Text("## Mes notes", "## My notes")
EMPTY_NOTES = Text(
    "<!-- Écris ici : questions à poser, noms des personnes, impressions. Cette "
    "partie est gardée quand le fichier est mis à jour. -->",
    "<!-- Write here: questions to ask, names of people, impressions. This part is "
    "kept when the file is updated. -->",
)
# The places where a skill was used, before « et 3 autres ».
MAX_PLACES = 3
# Enough to answer most questions, few enough to be learned.
MAX_EXAMPLES = 4
# Only to choose the examples. The weights of the score are in the grid.
LEVEL_WEIGHTS = {"required": 3, "recommended": 2, "plus": 1}
LANGUAGES = {"fr": Text("français", "French"), "en": Text("anglais", "English")}
MONTHS = [
    Text("janvier", "January"),
    Text("février", "February"),
    Text("mars", "March"),
    Text("avril", "April"),
    Text("mai", "May"),
    Text("juin", "June"),
    Text("juillet", "July"),
    Text("août", "August"),
    Text("septembre", "September"),
    Text("octobre", "October"),
    Text("novembre", "November"),
    Text("décembre", "December"),
]
NOTHING = "–"
UNKNOWN = Text("non précisé", "not given")


# --- What the profile proves --------------------------------------------------


def named(entry: dict[str, Any], key: str) -> str | None:
    """`job_title` or `name` in the interface language, or in the other one."""
    french, english = entry.get(f"{key}_fr"), entry.get(f"{key}_en")
    if current_language() == ENGLISH:
        return english or french
    return french or english


def entry_names(profile: dict[str, Any]) -> dict[str, str]:
    """The name of each experience and project, instead of its identifier.

    The title of the position is added when the user had several positions in
    the same company, then the year of its start when it is not enough.
    """
    names = {}
    experiences = profile["experiences"]
    for entry in experiences:
        company, title = entry.get("company"), named(entry, "job_title")
        same = [item for item in experiences if item.get("company") == company]
        name = company or title or entry["id"]
        if company and title and len(same) > 1:
            name = f"{company}, {title}"
            if sum(named(item, "job_title") == title for item in same) > 1:
                name += f" ({(entry.get('start') or str(UNKNOWN))[:4]})"
        names[entry["id"]] = name
    for entry in profile["projects"]:
        name = named(entry, "name") or entry["id"]
        # « Ludothèque : prêts de jeux » is known as « Ludothèque ».
        names[entry["id"]] = name.partition(colon())[0]
    return names


def latest_first(entry: dict[str, Any]) -> tuple[str, str]:
    end = entry.get("end") or ""
    return ("9999" if normalized(end) == normalized(PRESENT) else end), (
        entry.get("start") or ""
    )


def build_evidence(
    facts: dict[str, Any], profile: dict[str, Any], grid: dict[str, Any], today: date
) -> dict[str, Any]:
    """What the profile shows for this offer, on the day of the analysis.

    Kept in `analysis.json`: the profile changes later, and the coach counts the
    skills asked by the market from it.
    """
    names, known = entry_names(profile), profile_skills(profile)

    def described(entry: dict[str, Any], kind: str) -> dict[str, Any]:
        return {
            "id": entry["id"],
            "kind": kind,
            "name": names[entry["id"]],
            "start": entry.get("start"),
            "end": entry.get("end"),
        }

    skills = []
    for skill in asked_skills(facts["skills"], grid["skills"]["weights"]):
        owned = skill["profile_skill"]
        if normalized(owned or "") not in known:
            owned = None
        places = []
        if owned:
            found = proof_entries(owned, skill["names"], profile)
            for kind, entries in found.items():
                ordered = sorted(entries, key=latest_first, reverse=True)
                places += [described(entry, kind) for entry in ordered]
        proof = places[0]["kind"] if places else "listed" if owned else None
        skills.append(
            {
                "names": skill["names"],
                "level": skill["level"],
                "profile_skill": owned,
                "proof": proof,
                "places": places,
            }
        )
    matching = [
        entry
        for entry in profile["experiences"]
        if entry["id"] in facts["experience"]["matching"]
    ]
    months: set[int] = set()
    for entry in matching:
        months |= months_of(entry, today) or set()
    return {
        "skills": skills,
        "field": facts["experience"]["field"],
        "experiences": [described(entry, "experience") for entry in matching],
        "months": len(months),
        "remote_wanted": profile["search"]["remote"],
        "contracts_wanted": profile["search"]["contract_types"] or [],
        "degrees": [
            degree
            for item in profile.get("education") or []
            if (degree := degree_name(item))
        ],
    }


def degree_name(entry: dict[str, Any]) -> str | None:
    """The degree in the interface language, or the version that exists."""
    keys = [f"degree_{current_language()}", "degree_fr", "degree_en"]
    return next((entry[key] for key in keys if entry.get(key)), None)


# --- Text helpers, shared with the screen -------------------------------------


def cell(text: str) -> str:
    return text.replace("|", "\\|")


def bullets(title: str, items: list[str]) -> list[str]:
    return [f"**{title}**", "", *(f"- {item}" for item in items), ""] if items else []


def listed(items: list[str]) -> list[str]:
    return [*(f"- {item}" for item in items), ""] if items else []


def table(titles: list[str], rows: list[list[str]]) -> list[str]:
    lines = [titles, ["---"] * len(titles), *rows]
    return [*(f"| {' | '.join(map(cell, line))} |" for line in lines), ""]


def gap_text(gap: dict[str, Any]) -> str:
    if gap["type"] == "skill":
        return f"{gap['gap']} ({LEVELS[gap['level']]})"
    if gap["type"] == "language":
        detail = tr("absente de ton profil", "not in your profile")
        if gap["profile"]:
            detail = tr("niveau trop bas", "level too low")
        return tr(
            f"langue : {gap['gap']} ({detail})", f"language: {gap['gap']} ({detail})"
        )
    return f"{str(COMPONENTS[gap['type']]).lower()}{colon()}{gap['gap']}"


def strength_text(item: dict[str, Any]) -> str:
    """An analysis made before #101 only holds the identifier."""
    return f"{item['text']} ({item.get('name') or item['entry']})"


def score_table(score: dict[str, Any]) -> list[str]:
    rows = []
    for item in score["components"]:
        points = tr("non demandé", "not asked")
        if item["maximum"]:
            points = f"{item['points']}/{item['maximum']}"
        if item["malus"]:
            malus = item["malus"]
            points += tr(f" (malus : -{malus})", f" (penalty: -{malus})")
        # The first grid also counted the contract and the wishes (#117).
        label = str((COMPONENTS | OUTSIDE_SCORE).get(item["key"], item["key"]))
        rows.append([label, points, item["reason"]])
    titles = [tr("Critère", "Criterion"), "Points", tr("Pourquoi", "Why")]
    return table(titles, rows)


def outside_items(score: dict[str, Any]) -> list[str]:
    outside = score.get("outside") or {}
    return [
        f"{label}{colon()}{outside[key]}"
        for key, label in OUTSIDE_SCORE.items()
        if key in outside
    ]


def message_lines(analysis: dict[str, Any]) -> list[str]:
    """The message written for an AI in the offer, without its title."""
    message = analysis["message_to_ai"]
    lines = [f"> {' '.join(message['text'].split())}", ""]
    if message["trap_words"]:
        words = ", ".join(quoted(word) for word in message["trap_words"])
        lines += [
            tr(
                f"À ne jamais écrire dans ta candidature : {words}.",
                f"Never to write in your application: {words}.",
            ),
            "",
        ]
    if not analysis["stop"]:
        lines += [
            (
                tr(
                    "Il n'a pas été suivi. Si tu postules, un clin d'œil dans ta lettre "
                    "peut te démarquer : à toi de voir.",
                    "It was not followed. If you apply, a wink at it in your letter can make "
                    "you stand out: it is up to you.",
                )
            ),
            "",
        ]
    return lines


# --- The report ---------------------------------------------------------------


def long_day(text: str) -> str:
    """`"2026-12-01"` gives `"1er décembre 2026"` or `"December 1, 2026"`."""
    day = date.fromisoformat(text)
    number = "1er" if day.day == 1 else str(day.day)
    name = MONTHS[day.month - 1]
    return tr(f"{number} {name} {day.year}", f"{name} {day.day}, {day.year}")


def month(text: str | None) -> str:
    """`"2026-09"` gives `"09/2026"`. A year alone and « présent » stay."""
    match = re.match(r"(\d{4})-(\d{2})", text or "")
    if match:
        return f"{match[2]}/{match[1]}"
    if normalized(text or "") == normalized(PRESENT):
        return str(PRESENT_TEXT)
    return text or tr("date inconnue", "unknown date")


def place_text(place: dict[str, Any]) -> str:
    """`"Exemple SA (en cours)"` or `"projet Ludothèque (2025)"`."""
    end = place["end"] or ""
    when = end[:4]
    if normalized(end) == normalized(PRESENT):
        when = tr("en cours", "current")
    prefix = tr("projet ", "project ") if place["kind"] == "project" else ""
    return f"{prefix}{place['name']}{f' ({when})' if when else ''}"


def places_text(skill: dict[str, Any]) -> str:
    if not skill["profile_skill"]:
        return NOTHING
    if not skill["places"]:
        return tr("nulle part : à prouver", "nowhere: to prove")
    shown = [place_text(place) for place in skill["places"][:MAX_PLACES]]
    others = len(skill["places"]) - len(shown)
    if others:
        many = "s" if others > 1 else ""
        shown.append(tr(f"et {others} autre{many}", f"and {others} other{many}"))
    return ", ".join(shown)


def offered(names: list[str]) -> str:
    """`["AWS", "GCP", "Azure"]` gives `"AWS, GCP ou Azure"`."""
    return tr(" ou ", " or ").join([*filter(None, [", ".join(names[:-1])]), names[-1]])


def quoted(text: str | None) -> str:
    if not text:
        return NOTHING
    text = " ".join(text.split())
    return tr(f"« {text} »", f'"{text}"')


def count_text(skills: list[dict[str, Any]], level: str) -> str | None:
    """How many skills of a level the profile holds, and what proves them."""
    asked = [skill for skill in skills if skill["level"] == level]
    if not asked:
        return None
    label = {
        "required": Text("Compétences requises", "Skills required"),
        "recommended": Text(
            "Compétences fortement recommandées", "Skills strongly recommended"
        ),
        "plus": Text("Compétences « un plus »", 'Skills that are "a plus"'),
    }[level]
    owned = [skill for skill in asked if skill["profile_skill"]]
    kinds = {
        "experience": tr("utilisée{} en poste", "used in a position"),
        "project": tr("utilisée{} dans un projet seulement", "used in a project only"),
        "listed": tr("à prouver", "to prove"),
    }
    details = []
    for kind, text in kinds.items():
        number = sum(skill["proof"] == kind for skill in owned)
        if number:
            details.append(f"{number} {text.format('s' if number > 1 else '')}")
    result = tr(
        f"{label} : {len(owned)} sur {len(asked)} dans ton profil",
        f"{label}: {len(owned)} of {len(asked)} in your profile",
    )
    return f"{result} ({', '.join(details)})" if details else result


def salary_of(facts: dict[str, Any]) -> str | None:
    """The sentence of the offer that gives the salary, if any."""
    return facts["quotes"].get("salary")


def summary(analysis: dict[str, Any], evidence: dict[str, Any] | None) -> list[str]:
    items = []
    score = analysis["score"]
    if score:
        total = score["total"]
        items.append(
            tr("Correspondance avec l'offre : ", "Match with the offer: ")
            + (
                tr("non calculée", "not computed")
                if total is None
                else f"**{total}/100**"
            )
        )
    if evidence:
        counts = [count_text(evidence["skills"], level) for level in LEVELS]
        items += [text for text in counts if text]
        if evidence["experiences"]:
            title = tr("Expérience", "Experience")
            if evidence["field"]:
                title += tr(f" en {evidence['field']}", f" in {evidence['field']}")
            items.append(f"{title}{colon()}{duration(evidence['months'])}")
    if score:
        items += outside_items(score)
    if salary_of(analysis["facts"]):
        salary = quoted(salary_of(analysis["facts"]))
        items.append(tr(f"Salaire annoncé : {salary}", f"Salary given: {salary}"))
    points = len(analysis["alerts"])
    if points:
        items.append(tr(f"Alertes : {points}", f"Alerts: {points}"))
    return listed(items)


def contract_text(
    facts: dict[str, Any], evidence: dict[str, Any] | None, reason: str | None
) -> str:
    wanted = (evidence or {}).get("contracts_wanted")
    if not facts["contracts"] and wanted:
        names = offered([choice_name("contract_types", name) for name in wanted])
        return tr(f"tu cherches : {names}", f"you are looking for: {names}")
    return reason or NOTHING


def degree_text(
    degree: dict[str, Any], evidence: dict[str, Any] | None, reason: str
) -> str:
    """What the user holds, and whether it is enough."""
    if not degree["required"]:
        return NOTHING
    held = (evidence or {}).get("degrees")
    if not held:
        return reason
    result = tr("niveau non atteint", "level not reached")
    if degree["reached"]:
        result = tr("niveau atteint", "level reached")
    elif degree["equivalence"]:
        result = tr("équivalence acceptée", "equivalent accepted")
    return f"{result}{colon()}{', '.join(held)}"


def offer_table(analysis: dict[str, Any], evidence: dict[str, Any] | None) -> list[str]:
    """What the offer asks, what the user has, and the sentence that says it."""
    facts, score = analysis["facts"], analysis["score"]
    quotes = facts["quotes"]
    reasons = {item["key"]: item["reason"] for item in score["components"]}
    outside = reasons | (score.get("outside") or {})
    zone = NOTHING
    if facts["location"]:
        zone = tr("hors zone", "outside your areas")
        if facts["zone"]:
            zone = tr(
                f"dans ta zone : {facts['zone']}", f"in your area: {facts['zone']}"
            )
    unknown = str(UNKNOWN)
    wanted = evidence["remote_wanted"] if evidence else None
    if wanted:
        wanted = choice_name("remote", wanted)
    years = facts["experience"]["years"]
    languages = facts["languages"]
    rows = [
        [
            tr("Lieu", "Place"),
            facts["location"] or unknown,
            zone,
            quoted(quotes["location"]),
        ],
        [
            tr("Télétravail", "Remote work"),
            choice_name("remote", facts["remote"] or unknown),
            tr(f"tu veux : {wanted}", f"you want: {wanted}") if wanted else NOTHING,
            quoted(quotes["remote"]),
        ],
        [
            tr("Contrat", "Contract"),
            ", ".join(
                choice_name("contract_types", name) for name in facts["contracts"]
            )
            or unknown,
            contract_text(facts, evidence, outside.get("contract")),
            quoted(quotes["contracts"]),
        ],
        [
            tr("Salaire", "Salary"),
            tr("annoncé", "given") if salary_of(facts) else unknown,
            NOTHING,
            quoted(salary_of(facts)),
        ],
        [
            tr("Expérience", "Experience"),
            duration(round(years * 12))
            if years
            else tr("aucune durée demandée", "no duration asked"),
            reasons["experience"] if years else NOTHING,
            quoted(quotes["experience"]),
        ],
        [
            tr("Diplôme", "Degree"),
            facts["degree"]["required"] or tr("aucun exigé", "none required"),
            degree_text(facts["degree"], evidence, reasons["degree"]),
            quoted(quotes["degree"]),
        ],
        *(
            [
                tr("Langue", "Language"),
                item["name"],
                tr("niveau atteint", "level reached")
                if item["level_reached"]
                else tr("niveau non atteint", "level not reached"),
                quoted(item["quote"]),
            ]
            for item in languages
        ),
        [
            tr("Langue de l'annonce", "Language of the offer"),
            str(LANGUAGES.get(facts["language"], facts["language"])),
            NOTHING,
            NOTHING,
        ],
    ]
    titles = [
        "",
        tr("L'offre", "The offer"),
        tr("Ton profil", "Your profile"),
        tr("Dans l'annonce", "In the text of the offer"),
    ]
    return table(titles, rows)


def skill_table(skills: list[dict[str, Any]]) -> list[str]:
    rows = [
        [
            offered(skill["names"]),
            str(LEVELS[skill["level"]]),
            skill["profile_skill"] or tr("non", "no"),
            places_text(skill),
        ]
        for skill in skills
    ]
    titles = [
        tr("Demandé", "Asked"),
        tr("Niveau", "Level"),
        tr("Dans ton profil", "In your profile"),
        tr("Où tu l'as utilisé", "Where you used it"),
    ]
    if not rows:
        return [
            tr("L'offre ne cite aucune compétence.", "The offer names no skill."),
            "",
        ]
    return table(titles, rows)


def positions(evidence: dict[str, Any]) -> list[str]:
    """The experiences that count for this offer, with the skills asked used there.

    An offer that asks for no field in particular has no matching experience: the
    ones where a skill asked was used are shown anyway.
    """
    found = {item["id"]: (item, []) for item in evidence["experiences"]}
    for skill in evidence["skills"]:
        for place in skill["places"]:
            if place["kind"] == "experience":
                used = found.setdefault(place["id"], (place, []))[1]
                if skill["profile_skill"] not in used:
                    used.append(skill["profile_skill"])
    ordered = sorted(found.values(), key=lambda pair: latest_first(pair[0]))
    return [
        f"**{item['name']}** ({month(item['start'])} – {month(item['end'])})"
        + (f"{colon()}{', '.join(used)}" if used else "")
        for item, used in reversed(ordered)
    ]


def best_examples(skills: list[dict[str, Any]]) -> list[str]:
    """The few experiences and projects that cover the most skills asked.

    Each one is chosen for the skills that the former ones do not cover yet,
    the required ones first: together, they answer most of the offer.
    """
    covered: dict[str, set[int]] = {}
    places: dict[str, dict[str, Any]] = {}
    for number, skill in enumerate(skills):
        for place in skill["places"]:
            places.setdefault(place["id"], place)
            covered.setdefault(place["id"], set()).add(number)
    order = sorted(
        places.values(),
        key=lambda place: (place["kind"] == "experience", *latest_first(place)),
        reverse=True,
    )
    left = {number for numbers in covered.values() for number in numbers}
    chosen = []
    while left and len(chosen) < MAX_EXAMPLES:
        best = max(
            order,
            key=lambda place: sum(
                LEVEL_WEIGHTS[skills[number]["level"]]
                for number in covered[place["id"]] & left
            ),
        )
        left -= covered[best["id"]]
        names = [skills[number]["profile_skill"] for number in covered[best["id"]]]
        chosen.append((best, list(dict.fromkeys(names))))
    return [
        f"**{place_text(place)}**{colon()}{', '.join(names)}" for place, names in chosen
    ]


def together(names: list[str]) -> str:
    """`["Java", "C++"]` gives `"**Java** et **C++**"`."""
    bold = [f"**{name}**" for name in names]
    return tr(" et ", " and ").join([*filter(None, [", ".join(bold[:-1])]), bold[-1]])


def missing_text(names: list[str], level: str) -> str:
    """One piece of advice for all the skills missing at this level."""
    plural = "s" if len(names) > 1 else ""
    # « requise », « fortement recommandée »: only the end changes.
    return tr(
        f"{together(names)} ({LEVELS[level]}{plural}), absente{plural} de ton profil : "
        "dis-le simplement, cite ce que tu connais de plus proche, et comment tu "
        f"comptes {'les ' if plural else "l'"}apprendre.",
        f"{together(names)} ({LEVELS[level]}), not in your profile: say it simply, name "
        "the closest thing you know, and how you plan to learn "
        f"{'them' if plural else 'it'}.",
    )


def to_prepare(analysis: dict[str, Any], evidence: dict[str, Any] | None) -> list[str]:
    """The points a recruiter may raise, from the facts only."""
    items = []
    skills = evidence["skills"] if evidence else []
    important = ("required", "recommended")
    for level in important:
        names = [
            offered(skill["names"])
            for skill in skills
            if skill["level"] == level and not skill["profile_skill"]
        ]
        if names:
            items.append(missing_text(names, level))
    for skill in skills:
        level = LEVELS[skill["level"]]
        if skill["proof"] == "listed":
            items.append(
                tr(
                    f"**{skill['profile_skill']}** ({level}), dans ton profil sans aucun "
                    "exemple : prépare un cas concret, ou dis ton vrai niveau.",
                    f"**{skill['profile_skill']}** ({level}), in your profile without any "
                    "example: prepare a real case, or say your true level.",
                )
            )
        elif skill["proof"] == "project" and skill["level"] in important:
            items.append(
                tr(
                    f"**{skill['profile_skill']}** ({level}), utilisée dans un projet "
                    "mais pas en poste : prépare l'exemple de "
                    f"« {skill['places'][0]['name']} ».",
                    f"**{skill['profile_skill']}** ({level}), used in a project but not "
                    "in a position: prepare the example of "
                    f'"{skill["places"][0]["name"]}".',
                )
            )
    items += [
        tr(
            f"**Point faible possible** : {gap_text(gap)}.",
            f"**Possible weak point**: {gap_text(gap)}.",
        )
        for gap in analysis["gaps"]
        if gap["type"] != "skill"
    ]
    return items


def to_ask(facts: dict[str, Any]) -> list[str]:
    """What the offer does not say, or says twice in two ways."""
    items = [
        f"Contradiction{colon()}{item['reason']}." for item in facts["contradictions"]
    ]
    missing = {
        tr("le lieu de travail", "the place of work"): facts["location"],
        tr("le télétravail", "the remote work"): facts["remote"],
        tr("le type de contrat", "the type of contract"): facts["contracts"],
    }
    # An analysis made before #101 did not look for the salary.
    if "salary" in facts["quotes"]:
        missing[tr("le salaire", "the salary")] = facts["quotes"]["salary"]
    items += [
        tr(f"L'annonce ne précise pas {name}.", f"The offer does not give {name}.")
        for name, value in missing.items()
        if not value
    ]
    return items


def decision_text(decision: dict[str, Any] | None) -> str:
    if not decision:
        return tr("Pas encore prise.", "Not made yet.")
    reason = DISCARD_REASONS.get(decision["reason"] or "")
    detail = f" ({reason})" if reason else ""
    choice, day = str(DECISIONS[decision["choice"]]), long_day(decision["date"])
    return tr(
        f"**{choice.capitalize()}**{detail}, le {day}.",
        f"**{choice.capitalize()}**{detail}, on {day}.",
    )


def render_report(analysis: dict[str, Any]) -> str:
    """The whole report, without the notes of the user."""
    evidence, facts = analysis.get("evidence"), analysis["facts"]
    score = analysis["score"]
    link = str(UNKNOWN)
    if analysis["url"]:
        link = f"[{tr("ouvrir l'annonce", 'open the offer')}]({analysis['url']})"
    company = analysis["company"] or tr("non précisée", "not given")
    day = long_day(analysis["analysed_on"])
    lines = [
        f"# {analysis['title']}",
        "",
        *listed(
            [
                tr(f"**Entreprise** : {company}", f"**Company**: {company}"),
                tr(f"**Analysée le** : {day}", f"**Analyzed on**: {day}"),
                tr(f"**Lien** : {link}", f"**Link**: {link}"),
                tr(
                    f"**Texte complet de l'annonce** : `{OFFER_NAME}`, dans ce dossier",
                    f"**Full text of the offer**: `{OFFER_NAME}`, in this folder",
                ),
            ]
        ),
    ]

    def section(title: str, content: list[str]) -> None:
        if content:
            lines.extend([f"## {title}", "", *content])

    section(
        tr("Ta décision", "Your decision"), [decision_text(analysis["decision"]), ""]
    )
    if analysis["stop"]:
        reason = str(STOP_REASONS[analysis["stop"]])
        section(
            tr("Analyse arrêtée", "Analysis stopped"),
            [f"{reason[0].upper()}{reason[1:]}.", ""],
        )
    section(tr("En bref", "In short"), summary(analysis, evidence))
    if score:
        section(
            tr("Ce que demande l'offre", "What the offer asks for"),
            offer_table(analysis, evidence),
        )
    if evidence:
        section(
            tr("Les compétences demandées", "The skills asked"),
            skill_table(evidence["skills"]),
        )
        section(
            tr("Ton expérience pour ce poste", "Your experience for this position"),
            listed(positions(evidence)),
        )
        examples = best_examples(evidence["skills"])
        section(
            tr("Tes exemples les plus utiles", "Your most useful examples"),
            listed(examples),
        )
    strengths = [strength_text(item) for item in analysis["strengths"]]
    business = facts["business"]
    if score and business["level"] in ("partial", "strong"):
        reasons = {item["key"]: item["reason"] for item in score["components"]}
        strengths.append(
            tr(
                f"Atout métier : {reasons['business']}, pour {quoted(business['quote'])}",
                f"Business asset: {reasons['business']}, for {quoted(business['quote'])}",
            )
        )
    section(tr("Tes points forts", "Your strengths"), listed(strengths))
    section(
        tr("Les écarts", "The gaps"),
        listed([gap_text(gap) for gap in analysis["gaps"]]),
    )
    section(
        tr("À préparer avant l'entretien", "To prepare before the interview"),
        listed(to_prepare(analysis, evidence)),
    )
    section(
        tr("À demander au recruteur", "To ask the recruiter"), listed(to_ask(facts))
    )
    section(tr("Alertes", "Alerts"), listed(analysis["alerts"]))
    if analysis["message_to_ai"]:
        section(
            tr(
                "Un message pour les IA dans l'annonce",
                "A message for AIs in the offer",
            ),
            message_lines(analysis),
        )
    if score:
        detail = [str(SCORE_MEANING), "", *score_table(score)]
        if score.get("grid_version"):
            detail += [
                (
                    tr(
                        f"Grille de notation : version {score['grid_version']}. Ne compare "
                        "que des notes de la même version.",
                        f"Scoring grid: version {score['grid_version']}. Only compare scores "
                        "of the same version.",
                    )
                ),
                "",
            ]
        section(tr("Le détail de la note", "The details of the score"), detail)
    lines += [
        (
            tr(
                "Les faits ont été lus par une IA dans le texte de l'annonce : vérifie ceux "
                "qui comptent pour toi.",
                "The facts were read by an AI in the text of the offer: check the ones that "
                "matter to you.",
            )
        ),
        "",
    ]
    return "\n".join(lines)


# --- The file -----------------------------------------------------------------


def digest(text: str) -> str:
    """The mark of a text. Spaces at the end of the lines do not count."""
    lines = "\n".join(line.rstrip() for line in text.strip().splitlines())
    return hashlib.sha256(lines.encode("utf-8")).hexdigest()


def split_notes(text: str) -> tuple[str, str | None]:
    """The report, and the notes of the user when their title is still there."""
    titles = "|".join(map(re.escape, NOTES_TITLE.versions()))
    match = re.search(rf"^(?:{titles})[ \t]*$", text, re.MULTILINE)
    if match is None:
        return text, None
    return text[: match.start()], text[match.end() :].strip()


def save_report(
    analysis: dict[str, Any], folder: Path, former: dict[str, str] | None
) -> dict[str, str]:
    """Write the report, and return its name and its mark for `analysis.json`.

    `former` is what the last writing returned. It tells whether the user changed
    the report itself: this version then stays, and the next one is written
    beside it, with a copy of the notes.
    """
    path = folder / (former["file"] if former else f"{REPORT_STEM}.md")
    notes = None
    if path.is_file():
        report, notes = split_notes(path.read_text(encoding="utf-8-sig"))
        if former is None or notes is None or digest(report) != former["digest"]:
            number = 2
            while path.exists():
                path = folder / f"{REPORT_STEM}_v{number}.md"
                number += 1
    with in_language(analysis.get("interface_language")):
        report = render_report(analysis)
        text = f"{report}\n{NOTES_TITLE}\n\n{notes or EMPTY_NOTES}\n"
    path.write_text(text, encoding="utf-8")
    return {"file": path.name, "digest": digest(report)}
