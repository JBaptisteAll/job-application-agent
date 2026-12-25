"""Analyse a job offer and keep the decision of the user (issue #29).

`uv run analyse-offer` reads three work files:

- `user_data/work/profile.json`, the profile (`read-profile`, #27);
- `user_data/work/offer.txt`, the text of the offer;
- `user_data/work/offer_facts.json`, the facts read by the AI.

It checks the facts (`offer_facts.py`), computes the score (`scoring.py`),
creates the folder of the application with the offer and `analysis.json`,
and shows the analysis. Facts with a problem are listed for the AI to fix,
and nothing is written.

`uv run decide-offer <folder> apply|discard` then writes the decision of the
user in `analysis.json`. A discarded offer keeps its folder, for the coach
(#71, #72). Nothing is generated here: the CV and the cover letter are #28.

An offer already analysed is found by its text, or by its link (`offer_links.py`):
a page copied twice is rarely the same (« publiée il y a 3 jours »). Without a
link, the same company and title with almost the same words are the same offer.
Without a decision, its
folder is updated. With one, `--again` is needed to analyse it once more.

No AI is called here. Messages are in French for now. English texts are
tracked in #55.
"""

import argparse
import sys
from dataclasses import asdict
from datetime import date, datetime
from pathlib import Path
from typing import Any

from job_application_agent.console import use_utf8_output
from job_application_agent.init_profile import write_json
from job_application_agent.offer_facts import STOP_REASONS, alerts, check_offer_facts
from job_application_agent.offer_links import clean_url, same_offer
from job_application_agent.paths import (
    ANALYSIS_NAME,
    APPLICATIONS_FOLDER,
    OFFER_FACTS_PATH,
    OFFER_HIDDEN_PATH,
    OFFER_NAME,
    OFFER_PATH,
    PROFILE_PATH,
    application_folder,
)
from job_application_agent.profile_reader import normalized
from job_application_agent.scoring import (
    COMPONENTS,
    LEVELS,
    OUTSIDE_SCORE,
    GridError,
    Score,
    load_grid,
    missing_skills,
    score_offer,
    with_best_choices,
)
from job_application_agent.write_profile import WriteError, read_json

# 2: the score holds the version of its grid, `unproven` and `outside` (#117).
SCHEMA_VERSION = 2
SCORE_MEANING = (
    "Elle compare ton profil avec ce que l'offre demande. Ce n'est pas ta chance "
    "d'être pris : personne ne connaît les autres candidats."
)
# Two copies of one offer share almost every word; two offers of one company
# share its presentation, but not their missions and requirements.
SAME_OFFER_LIKENESS = 0.8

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


class AnalysisError(Exception):
    """An expected problem, shown to the user as a plain message."""


# --- The analysis -------------------------------------------------------------


def find_gaps(
    facts: dict[str, Any], profile: dict[str, Any], grid: dict[str, Any], score: Score
) -> list[dict[str, Any]]:
    """What the offer asks and the profile does not have.

    `profile` names what the profile has instead (a language whose level is
    too low), or is None when it has nothing.
    """
    gaps = [
        {
            "type": "skill",
            "gap": " ou ".join(skill["names"]),
            "level": skill["level"],
            "profile": None,
        }
        for skill in missing_skills(facts, profile, grid)
    ]
    gaps += [
        {
            "type": "language",
            "gap": item["name"],
            "level": "required",
            "profile": item["profile_language"],
        }
        for item in facts["languages"]
        if not (item["level_reached"] and item["profile_language"])
    ]
    for component in score.components:
        lost = component.points < component.maximum
        # A general business sense is not a gap: only a missing one is.
        missing = component.key == "business" and not component.points
        if lost and (component.key in ("experience", "degree") or missing):
            gaps.append(
                {
                    "type": component.key,
                    "gap": component.reason,
                    "level": "required",
                    "profile": None,
                }
            )
    return gaps


def build_analysis(
    facts: dict[str, Any],
    profile: dict[str, Any],
    offer: str,
    grid: dict[str, Any],
    today: date,
) -> dict[str, Any]:
    """The content of `analysis.json`. An offer that stops gets no score."""
    facts = with_best_choices(facts, profile)
    if facts["url"]:
        facts = facts | {"url": clean_url(facts["url"])}
    score = None if facts["stop"] else score_offer(facts, profile, grid, today)
    return {
        "schema_version": SCHEMA_VERSION,
        "analysed_on": today.isoformat(),
        "title": facts["title"],
        "company": facts["company"],
        "url": facts["url"],
        "stop": facts["stop"],
        "score": None
        if score is None
        else {
            "grid_version": grid["version"],
            "total": score.total,
            "components": [asdict(component) for component in score.components],
            "unproven": score.unproven,
            "outside": score.outside,
        },
        "strengths": facts["strengths"],
        "gaps": [] if score is None else find_gaps(facts, profile, grid, score),
        "alerts": alerts(facts, profile, offer),
        "message_to_ai": facts["message_to_ai"],
        "decision": None,
        "facts": facts,
    }


# --- The text shown to the user -----------------------------------------------


def cell(text: str) -> str:
    return text.replace("|", "\\|")


def bullets(title: str, items: list[str]) -> list[str]:
    return [f"**{title}**", "", *(f"- {item}" for item in items), ""] if items else []


def gap_text(gap: dict[str, Any]) -> str:
    if gap["type"] == "skill":
        return f"{gap['gap']} ({LEVELS[gap['level']]})"
    if gap["type"] == "language":
        detail = "niveau trop bas" if gap["profile"] else "absente de ton profil"
        return f"langue : {gap['gap']} ({detail})"
    return f"{COMPONENTS[gap['type']].lower()} : {gap['gap']}"


def render_analysis(analysis: dict[str, Any], folder: Path) -> str:
    """The analysis in Markdown, shown by the skill as it is."""
    company = analysis["company"] or "entreprise non précisée"
    lines = [f"## {analysis['title']} · {company}", ""]
    if analysis["stop"]:
        reason = STOP_REASONS[analysis["stop"]]
        lines += [f"**Analyse arrêtée** : {reason}.", ""]
        lines += ["Ni CV ni lettre ne seront générés pour cette offre.", ""]
    else:
        score = analysis["score"]
        if score["total"] is None:
            lines += [
                "**Correspondance avec l'offre : non calculée**",
                "",
                "L'offre ne cite aucune compétence à comparer avec ton profil.",
                "",
            ]
        else:
            lines += [
                f"**Correspondance avec l'offre : {score['total']}/100**",
                "",
                SCORE_MEANING,
                "",
            ]
        lines += ["| Critère | Points | Pourquoi |", "| --- | --- | --- |"]
        for item in score["components"]:
            points = "non demandé"
            if item["maximum"]:
                points = f"{item['points']}/{item['maximum']}"
            if item["malus"]:
                points += f" (malus : -{item['malus']})"
            lines.append(
                f"| {COMPONENTS[item['key']]} | {points} | {cell(item['reason'])} |"
            )
        lines.append("")
        lines += bullets(
            "Hors de la note",
            [
                f"{label} : {score['outside'][key]}"
                for key, label in OUTSIDE_SCORE.items()
            ],
        )
    lines += bullets(
        "Points forts",
        [f"{item['text']} (`{item['entry']}`)" for item in analysis["strengths"]],
    )
    lines += bullets("Écarts", [gap_text(gap) for gap in analysis["gaps"]])
    if any(gap["type"] == "skill" for gap in analysis["gaps"]):
        lines += [
            (
                "Tu as déjà l'une de ces compétences ? Ajoute-la dans la section 6 de "
                "`user_data/profil.md`, puis relance l'analyse : elle comptera."
            ),
            "",
        ]
    unproven = analysis["score"]["unproven"] if analysis["score"] else []
    if unproven:
        lines += bullets("Compétences à prouver", unproven)
        lines += [
            (
                "Aucune expérience ni aucun projet n'en parle, donc elles comptent "
                "moins. Si tu les as vraiment utilisées, écris où dans "
                "`user_data/experiences.md` ou `user_data/projets.md`, puis relance "
                "l'analyse."
            ),
            "",
        ]
    lines += bullets("Alertes, sans effet sur la note", analysis["alerts"])
    if analysis["message_to_ai"]:
        message = analysis["message_to_ai"]
        lines += ["**L'offre contient un message pour les IA**", ""]
        lines += [f"> {' '.join(message['text'].split())}", ""]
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
    return "\n".join([*lines, f"Dossier : {folder.as_posix()}"])


# --- The folder of the application --------------------------------------------


def same_words(first: str, second: str) -> float:
    """The share of words that two texts have in common, from 0 to 1."""
    one, two = set(normalized(first).split()), set(normalized(second).split())
    return len(one & two) / len(one | two) if one | two else 0.0


def same_position(analysis: dict[str, Any], facts: dict[str, Any]) -> bool:
    return all(
        normalized(analysis.get(key) or "") == normalized(facts[key] or "")
        for key in ("company", "title")
    )


def is_same_offer(
    analysis: dict[str, Any], text: str, facts: dict[str, Any], offer: str
) -> bool:
    """Whether an analysis already made is about this offer.

    The number of the offer decides on LinkedIn and Indeed. Otherwise, it is the
    same text, or the same company and title with the same link or almost the
    same words: the skill does not always cut a page at the same place. On
    another site, the link alone may be a page of several offers.
    """
    first, second = analysis.get("url"), facts["url"]
    if first and second:
        same = same_offer(first, second)
        if same is not None:
            return same
    likeness = same_words(text, offer)
    if likeness == 1:
        return True
    if not same_position(analysis, facts):
        return False
    if first and second:
        return clean_url(first) == clean_url(second)
    return likeness >= SAME_OFFER_LIKENESS


def find_analysed(
    offer: str, facts: dict[str, Any], root: Path = APPLICATIONS_FOLDER
) -> Path | None:
    """The latest folder that holds the same offer, or None."""
    found = [
        path.parent
        for path in root.glob(f"*/{OFFER_NAME}")
        if (path.parent / ANALYSIS_NAME).is_file()
        and is_same_offer(
            read_json(path.parent / ANALYSIS_NAME),
            path.read_text(encoding="utf-8"),
            facts,
            offer,
        )
    ]
    if not found:
        return None
    return max(
        found,
        key=lambda folder: (
            read_json(folder / ANALYSIS_NAME).get("analysed_on") or "",
            folder.name,
        ),
    )


def choose_folder(offer: str, facts: dict[str, Any], today: date, again: bool) -> Path:
    """The folder to write in: the one of the same offer, or a new one."""
    folder = find_analysed(offer, facts)
    if folder is None:
        return application_folder(facts["company"], today)
    decision = read_json(folder / ANALYSIS_NAME).get("decision")
    if not decision:
        return folder
    if again:
        return application_folder(facts["company"], today)
    raise AnalysisError(
        f"Cette offre est déjà analysée dans {folder.as_posix()} (décision du "
        f"{decision['date']} : {DECISIONS[decision['choice']]}). Pour l'analyser à "
        "nouveau dans un autre dossier, ajoute --again."
    )


def read_offer(path: Path = OFFER_PATH) -> str:
    try:
        offer = path.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        raise AnalysisError(f"Fichier introuvable : {path.as_posix()}") from None
    except UnicodeDecodeError:
        raise AnalysisError(
            f"{path.as_posix()} : fichier illisible. Enregistre-le en UTF-8."
        ) from None
    if not offer.strip():
        raise AnalysisError(f"Le texte de l'offre est vide : {path.as_posix()}")
    return offer


def analyse(again: bool, today: date) -> tuple[dict[str, Any], Path]:
    """Check the facts, then write the folder of the application."""
    if not PROFILE_PATH.is_file():
        raise AnalysisError(
            f"{PROFILE_PATH.as_posix()} introuvable : lance d'abord "
            "« uv run read-profile »."
        )
    profile, offer = read_json(PROFILE_PATH), read_offer()
    facts = read_json(OFFER_FACTS_PATH)
    hidden = ""
    if OFFER_HIDDEN_PATH.is_file():
        hidden = OFFER_HIDDEN_PATH.read_text(encoding="utf-8")
    problems = check_offer_facts(facts, profile, offer, hidden)
    if problems:
        listed = "\n".join(f"- {problem}" for problem in problems)
        raise AnalysisError(
            f"Faits à corriger dans {OFFER_FACTS_PATH.as_posix()} :\n{listed}"
        )
    analysis = build_analysis(facts, profile, offer, load_grid(), today)
    folder = choose_folder(offer, facts, today, again)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / OFFER_NAME).write_text(offer, encoding="utf-8")
    write_json(analysis, folder / ANALYSIS_NAME)
    return analysis, folder


# --- The decision -------------------------------------------------------------


def decide(folder: Path, choice: str, reason: str | None, today: date) -> None:
    """Write the decision of the user. A later one replaces the first."""
    path = folder / ANALYSIS_NAME
    inside = folder.resolve().parent == APPLICATIONS_FOLDER.resolve()
    if not inside or not path.is_file():
        raise AnalysisError(
            f"Aucune analyse dans {folder.as_posix()}. Donne un dossier de "
            f"{APPLICATIONS_FOLDER.as_posix()}/."
        )
    analysis = read_json(path)
    if choice == "apply":
        if analysis["stop"]:
            raise AnalysisError(
                f"Impossible de postuler : {STOP_REASONS[analysis['stop']]}."
            )
        if reason:
            raise AnalysisError("--reason ne sert que pour écarter une offre.")
    analysis["decision"] = {
        "choice": choice,
        "date": today.isoformat(),
        "reason": reason,
    }
    write_json(analysis, path)


# --- Commands -----------------------------------------------------------------


def today_here() -> date:
    return datetime.now().astimezone().date()


def main(argv: list[str] | None = None) -> int:
    """Run `analyse-offer` and return its exit code (0 on success, 1 on error)."""
    use_utf8_output()
    parser = argparse.ArgumentParser(
        prog="analyse-offer",
        description="Note une offre et crée son dossier de candidature.",
    )
    parser.add_argument(
        "--again",
        action="store_true",
        help="analyse à nouveau une offre déjà décidée, dans un autre dossier",
    )
    args = parser.parse_args(argv)
    try:
        analysis, folder = analyse(args.again, today_here())
    except (AnalysisError, GridError, WriteError) as error:
        print(error, file=sys.stderr)
        return 1
    print(render_analysis(analysis, folder))
    return 0


def main_decide(argv: list[str] | None = None) -> int:
    """Run `decide-offer` and return its exit code (0 on success, 1 on error)."""
    use_utf8_output()
    parser = argparse.ArgumentParser(
        prog="decide-offer",
        description="Note ta décision dans l'analyse d'une offre.",
    )
    parser.add_argument("folder", type=Path, help="dossier de la candidature")
    parser.add_argument(
        "choice", choices=list(DECISIONS), help="apply : postuler ; discard : écarter"
    )
    parser.add_argument(
        "--reason",
        choices=list(DISCARD_REASONS),
        help="raison pour écarter l'offre (facultative)",
    )
    args = parser.parse_args(argv)
    try:
        decide(args.folder, args.choice, args.reason, today_here())
    except (AnalysisError, WriteError) as error:
        print(error, file=sys.stderr)
        return 1
    reason = f" ({DISCARD_REASONS[args.reason]})" if args.reason else ""
    print(
        f"Décision notée : {DECISIONS[args.choice]}{reason}. "
        f"Dossier : {args.folder.as_posix()}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
