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

Messages are in French for now. English texts are tracked in #55.
"""

import hashlib
import re
from datetime import date
from pathlib import Path
from typing import Any

from job_application_agent.offer_facts import STOP_REASONS
from job_application_agent.paths import OFFER_NAME, REPORT_STEM
from job_application_agent.profile_reader import normalized
from job_application_agent.profile_writer import PRESENT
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

DECISIONS = {"apply": "postuler", "discard": "écarter"}
# Why an offer is discarded, for the coach (#71).
DISCARD_REASONS = {
    "skills": "compétences",
    "seniority": "niveau demandé",
    "location": "hors zone",
    "contract": "contrat",
    "company": "entreprise",
    "other": "autre",
}
SCORE_MEANING = (
    "Elle compare ton profil avec ce que l'offre demande. Ce n'est pas ta chance "
    "d'être pris : personne ne connaît les autres candidats."
)
NOTES_TITLE = "## Mes notes"
EMPTY_NOTES = (
    "<!-- Écris ici : questions à poser, noms des personnes, impressions. Cette "
    "partie est gardée quand le fichier est mis à jour. -->"
)
# The places where a skill was used, before « et 3 autres ».
MAX_PLACES = 3
# Enough to answer most questions, few enough to be learned.
MAX_EXAMPLES = 4
# Only to choose the examples. The weights of the score are in the grid.
LEVEL_WEIGHTS = {"required": 3, "recommended": 2, "plus": 1}
LANGUAGES = {"fr": "français", "en": "anglais"}
MONTHS = [
    "janvier",
    "février",
    "mars",
    "avril",
    "mai",
    "juin",
    "juillet",
    "août",
    "septembre",
    "octobre",
    "novembre",
    "décembre",
]
NOTHING = "–"
UNKNOWN = "non précisé"


# --- What the profile proves --------------------------------------------------


def entry_names(profile: dict[str, Any]) -> dict[str, str]:
    """The name of each experience and project, instead of its identifier.

    The title of the position is added when the user had several positions in
    the same company, then the year of its start when it is not enough.
    """
    names = {}
    experiences = profile["experiences"]
    for entry in experiences:
        company, title = entry.get("company"), entry.get("job_title_fr")
        same = [item for item in experiences if item.get("company") == company]
        name = company or title or entry["id"]
        if company and title and len(same) > 1:
            name = f"{company}, {title}"
            if sum(item.get("job_title_fr") == title for item in same) > 1:
                name += f" ({(entry.get('start') or UNKNOWN)[:4]})"
        names[entry["id"]] = name
    for entry in profile["projects"]:
        name = entry.get("name_fr") or entry.get("name_en") or entry["id"]
        # « ClimAdvisor : fiabilité des prévisions » is known as « ClimAdvisor ».
        names[entry["id"]] = name.partition(" : ")[0]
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
            item["degree"] for item in profile.get("education") or [] if item["degree"]
        ],
    }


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
        detail = "niveau trop bas" if gap["profile"] else "absente de ton profil"
        return f"langue : {gap['gap']} ({detail})"
    return f"{COMPONENTS[gap['type']].lower()} : {gap['gap']}"


def strength_text(item: dict[str, Any]) -> str:
    """An analysis made before #101 only holds the identifier."""
    return f"{item['text']} ({item.get('name') or item['entry']})"


def score_table(score: dict[str, Any]) -> list[str]:
    rows = []
    for item in score["components"]:
        points = "non demandé"
        if item["maximum"]:
            points = f"{item['points']}/{item['maximum']}"
        if item["malus"]:
            points += f" (malus : -{item['malus']})"
        # The first grid also counted the contract and the wishes (#117).
        label = (COMPONENTS | OUTSIDE_SCORE).get(item["key"], item["key"])
        rows.append([label, points, item["reason"]])
    return table(["Critère", "Points", "Pourquoi"], rows)


def outside_items(score: dict[str, Any]) -> list[str]:
    outside = score.get("outside") or {}
    return [
        f"{label} : {outside[key]}"
        for key, label in OUTSIDE_SCORE.items()
        if key in outside
    ]


def message_lines(analysis: dict[str, Any]) -> list[str]:
    """The message written for an AI in the offer, without its title."""
    message = analysis["message_to_ai"]
    lines = [f"> {' '.join(message['text'].split())}", ""]
    if message["trap_words"]:
        words = ", ".join(f"« {word} »" for word in message["trap_words"])
        lines += [f"À ne jamais écrire dans ta candidature : {words}.", ""]
    if not analysis["stop"]:
        lines += [
            (
                "Il n'a pas été suivi. Si tu postules, un clin d'œil dans ta lettre "
                "peut te démarquer : à toi de voir."
            ),
            "",
        ]
    return lines


# --- The report ---------------------------------------------------------------


def long_day(text: str) -> str:
    """`"2026-12-01"` gives `"1er décembre 2026"`."""
    day = date.fromisoformat(text)
    number = "1er" if day.day == 1 else str(day.day)
    return f"{number} {MONTHS[day.month - 1]} {day.year}"


def month(text: str | None) -> str:
    """`"2026-09"` gives `"09/2026"`. A year alone and « présent » stay."""
    match = re.match(r"(\d{4})-(\d{2})", text or "")
    return f"{match[2]}/{match[1]}" if match else text or "date inconnue"


def place_text(place: dict[str, Any]) -> str:
    """`"Odysis (en cours)"` or `"projet ClimAdvisor (2025)"`."""
    end = place["end"] or ""
    when = "en cours" if normalized(end) == normalized(PRESENT) else end[:4]
    prefix = "projet " if place["kind"] == "project" else ""
    return f"{prefix}{place['name']}{f' ({when})' if when else ''}"


def places_text(skill: dict[str, Any]) -> str:
    if not skill["profile_skill"]:
        return NOTHING
    if not skill["places"]:
        return "nulle part : à prouver"
    shown = [place_text(place) for place in skill["places"][:MAX_PLACES]]
    others = len(skill["places"]) - len(shown)
    if others:
        shown.append(f"et {others} autre{'s' if others > 1 else ''}")
    return ", ".join(shown)


def offered(names: list[str]) -> str:
    """`["AWS", "GCP", "Azure"]` gives `"AWS, GCP ou Azure"`."""
    return " ou ".join([*filter(None, [", ".join(names[:-1])]), names[-1]])


def quoted(text: str | None) -> str:
    return f"« {' '.join(text.split())} »" if text else NOTHING


def count_text(skills: list[dict[str, Any]], level: str) -> str | None:
    """How many skills of a level the profile holds, and what proves them."""
    asked = [skill for skill in skills if skill["level"] == level]
    if not asked:
        return None
    label = {
        "required": "Compétences requises",
        "recommended": "Compétences fortement recommandées",
        "plus": "Compétences « un plus »",
    }[level]
    owned = [skill for skill in asked if skill["profile_skill"]]
    kinds = {
        "experience": "utilisée{} en poste",
        "project": "utilisée{} dans un projet seulement",
        "listed": "à prouver",
    }
    details = []
    for kind, text in kinds.items():
        number = sum(skill["proof"] == kind for skill in owned)
        if number:
            details.append(f"{number} {text.format('s' if number > 1 else '')}")
    result = f"{label} : {len(owned)} sur {len(asked)} dans ton profil"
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
            "Correspondance avec l'offre : "
            + ("non calculée" if total is None else f"**{total}/100**")
        )
    if evidence:
        counts = [count_text(evidence["skills"], level) for level in LEVELS]
        items += [text for text in counts if text]
        if evidence["experiences"]:
            field = f" en {evidence['field']}" if evidence["field"] else ""
            items.append(f"Expérience{field} : {duration(evidence['months'])}")
    if score:
        items += outside_items(score)
    if salary_of(analysis["facts"]):
        items.append(f"Salaire annoncé : {quoted(salary_of(analysis['facts']))}")
    points = len(analysis["alerts"])
    if points:
        items.append(f"Alertes : {points}")
    return listed(items)


def contract_text(
    facts: dict[str, Any], evidence: dict[str, Any] | None, reason: str | None
) -> str:
    wanted = (evidence or {}).get("contracts_wanted")
    if not facts["contracts"] and wanted:
        return f"tu cherches : {offered(wanted)}"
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
    result = "niveau non atteint"
    if degree["reached"]:
        result = "niveau atteint"
    elif degree["equivalence"]:
        result = "équivalence acceptée"
    return f"{result} : {', '.join(held)}"


def offer_table(analysis: dict[str, Any], evidence: dict[str, Any] | None) -> list[str]:
    """What the offer asks, what the user has, and the sentence that says it."""
    facts, score = analysis["facts"], analysis["score"]
    quotes = facts["quotes"]
    reasons = {item["key"]: item["reason"] for item in score["components"]}
    outside = reasons | (score.get("outside") or {})
    zone = NOTHING
    if facts["location"]:
        zone = f"dans ta zone : {facts['zone']}" if facts["zone"] else "hors zone"
    wanted = evidence["remote_wanted"] if evidence else None
    years = facts["experience"]["years"]
    languages = facts["languages"]
    rows = [
        ["Lieu", facts["location"] or UNKNOWN, zone, quoted(quotes["location"])],
        [
            "Télétravail",
            facts["remote"] or UNKNOWN,
            f"tu veux : {wanted}" if wanted else NOTHING,
            quoted(quotes["remote"]),
        ],
        [
            "Contrat",
            ", ".join(facts["contracts"]) or UNKNOWN,
            contract_text(facts, evidence, outside.get("contract")),
            quoted(quotes["contracts"]),
        ],
        [
            "Salaire",
            "annoncé" if salary_of(facts) else UNKNOWN,
            NOTHING,
            quoted(salary_of(facts)),
        ],
        [
            "Expérience",
            duration(round(years * 12)) if years else "aucune durée demandée",
            reasons["experience"] if years else NOTHING,
            quoted(quotes["experience"]),
        ],
        [
            "Diplôme",
            facts["degree"]["required"] or "aucun exigé",
            degree_text(facts["degree"], evidence, reasons["degree"]),
            quoted(quotes["degree"]),
        ],
        *(
            [
                "Langue",
                item["name"],
                "niveau atteint" if item["level_reached"] else "niveau non atteint",
                quoted(item["quote"]),
            ]
            for item in languages
        ),
        [
            "Langue de l'annonce",
            LANGUAGES.get(facts["language"], facts["language"]),
            NOTHING,
            NOTHING,
        ],
    ]
    return table(["", "L'offre", "Ton profil", "Dans l'annonce"], rows)


def skill_table(skills: list[dict[str, Any]]) -> list[str]:
    rows = [
        [
            offered(skill["names"]),
            LEVELS[skill["level"]],
            skill["profile_skill"] or "non",
            places_text(skill),
        ]
        for skill in skills
    ]
    titles = ["Demandé", "Niveau", "Dans ton profil", "Où tu l'as utilisé"]
    return table(titles, rows) if rows else ["L'offre ne cite aucune compétence.", ""]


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
        + (f" : {', '.join(used)}" if used else "")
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
    return [f"**{place_text(place)}** : {', '.join(names)}" for place, names in chosen]


def together(names: list[str]) -> str:
    """`["Java", "C++"]` gives `"**Java** et **C++**"`."""
    bold = [f"**{name}**" for name in names]
    return " et ".join([*filter(None, [", ".join(bold[:-1])]), bold[-1]])


def missing_text(names: list[str], level: str) -> str:
    """One piece of advice for all the skills missing at this level."""
    plural = "s" if len(names) > 1 else ""
    # « requise », « fortement recommandée »: only the end changes.
    return (
        f"{together(names)} ({LEVELS[level]}{plural}), absente{plural} de ton profil : "
        "dis-le simplement, cite ce que tu connais de plus proche, et comment tu "
        f"comptes {'les ' if plural else "l'"}apprendre."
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
                f"**{skill['profile_skill']}** ({level}), dans ton profil sans aucun "
                "exemple : prépare un cas concret, ou dis ton vrai niveau."
            )
        elif skill["proof"] == "project" and skill["level"] in important:
            items.append(
                f"**{skill['profile_skill']}** ({level}), utilisée dans un projet mais "
                f"pas en poste : prépare l'exemple de « {skill['places'][0]['name']} »."
            )
    items += [
        f"**Point faible possible** : {gap_text(gap)}."
        for gap in analysis["gaps"]
        if gap["type"] != "skill"
    ]
    return items


def to_ask(facts: dict[str, Any]) -> list[str]:
    """What the offer does not say, or says twice in two ways."""
    items = [f"Contradiction : {item['reason']}." for item in facts["contradictions"]]
    missing = {
        "le lieu de travail": facts["location"],
        "le télétravail": facts["remote"],
        "le type de contrat": facts["contracts"],
    }
    # An analysis made before #101 did not look for the salary.
    if "salary" in facts["quotes"]:
        missing["le salaire"] = facts["quotes"]["salary"]
    items += [
        f"L'annonce ne précise pas {name}."
        for name, value in missing.items()
        if not value
    ]
    return items


def decision_text(decision: dict[str, Any] | None) -> str:
    if not decision:
        return "Pas encore prise."
    reason = DISCARD_REASONS.get(decision["reason"] or "")
    detail = f" ({reason})" if reason else ""
    return (
        f"**{DECISIONS[decision['choice']].capitalize()}**{detail}, le "
        f"{long_day(decision['date'])}."
    )


def render_report(analysis: dict[str, Any]) -> str:
    """The whole report, without the notes of the user."""
    evidence, facts = analysis.get("evidence"), analysis["facts"]
    score = analysis["score"]
    link = f"[ouvrir l'annonce]({analysis['url']})" if analysis["url"] else UNKNOWN
    lines = [
        f"# {analysis['title']}",
        "",
        *listed(
            [
                f"**Entreprise** : {analysis['company'] or 'non précisée'}",
                f"**Analysée le** : {long_day(analysis['analysed_on'])}",
                f"**Lien** : {link}",
                f"**Texte complet de l'annonce** : `{OFFER_NAME}`, dans ce dossier",
            ]
        ),
    ]

    def section(title: str, content: list[str]) -> None:
        if content:
            lines.extend([f"## {title}", "", *content])

    section("Ta décision", [decision_text(analysis["decision"]), ""])
    if analysis["stop"]:
        reason = STOP_REASONS[analysis["stop"]]
        section("Analyse arrêtée", [f"{reason[0].upper()}{reason[1:]}.", ""])
    section("En bref", summary(analysis, evidence))
    if score:
        section("Ce que demande l'offre", offer_table(analysis, evidence))
    if evidence:
        section("Les compétences demandées", skill_table(evidence["skills"]))
        section(
            "Ton expérience pour ce poste",
            listed(positions(evidence)),
        )
        examples = best_examples(evidence["skills"])
        section("Tes exemples les plus utiles", listed(examples))
    strengths = [strength_text(item) for item in analysis["strengths"]]
    business = facts["business"]
    if score and business["level"] in ("partial", "strong"):
        reasons = {item["key"]: item["reason"] for item in score["components"]}
        strengths.append(
            f"Atout métier : {reasons['business']}, pour {quoted(business['quote'])}"
        )
    section("Tes points forts", listed(strengths))
    section("Les écarts", listed([gap_text(gap) for gap in analysis["gaps"]]))
    section("À préparer avant l'entretien", listed(to_prepare(analysis, evidence)))
    section("À demander au recruteur", listed(to_ask(facts)))
    section("Alertes", listed(analysis["alerts"]))
    if analysis["message_to_ai"]:
        section("Un message pour les IA dans l'annonce", message_lines(analysis))
    if score:
        detail = [SCORE_MEANING, "", *score_table(score)]
        if score.get("grid_version"):
            detail += [
                (
                    f"Grille de notation : version {score['grid_version']}. Ne compare "
                    "que des notes de la même version."
                ),
                "",
            ]
        section("Le détail de la note", detail)
    lines += [
        (
            "Les faits ont été lus par une IA dans le texte de l'annonce : vérifie ceux "
            "qui comptent pour toi."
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
    match = re.search(rf"^{re.escape(NOTES_TITLE)}[ \t]*$", text, re.MULTILINE)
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
    report = render_report(analysis)
    path.write_text(
        f"{report}\n{NOTES_TITLE}\n\n{notes or EMPTY_NOTES}\n", encoding="utf-8"
    )
    return {"file": path.name, "digest": digest(report)}
