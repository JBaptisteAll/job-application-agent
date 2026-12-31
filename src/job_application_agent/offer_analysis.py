"""Analyse a job offer and keep the decision of the user (issue #29).

`uv run analyse-offer` reads three work files:

- `user_data/work/profile.json`, the profile (`read-profile`, #27);
- `user_data/work/offer.txt`, the text of the offer;
- `user_data/work/offer_facts.json`, the facts read by the AI.

It checks the facts (`offer_facts.py`), computes the score (`scoring.py`),
creates the folder of the application with the offer and `analysis.json`,
and shows the analysis. Facts with a problem are listed for the AI to fix,
and nothing is written. The screen shows a short analysis; the full one is in
`analyse.md`, for the user (`offer_report.py`, #101).

`uv run decide-offer <folder> apply|discard` then writes the decision of the
user in `analysis.json` and in the report. A discarded offer keeps its folder, for the coach
(#71, #72). Nothing is generated here: the CV and the cover letter are #28.

An offer already analysed is found by its text, or by its link (`offer_links.py`):
a page copied twice is rarely the same (« publiée il y a 3 jours »). Without a
link, the same company and title with almost the same words are the same offer.
Without a decision, its
folder is updated. With one, `--again` is needed to analyse it once more.

No AI is called here. The analysis keeps the interface language of its day
(`interface_language`), so that its report is never written in two (#55).
"""

import argparse
import sys
from dataclasses import asdict
from datetime import date, datetime
from pathlib import Path
from typing import Any

from job_application_agent.console import use_utf8_output
from job_application_agent.init_profile import write_json
from job_application_agent.language import (
    current_language,
    tr,
    use_interface_language,
)
from job_application_agent.offer_facts import STOP_REASONS, alerts, check_offer_facts
from job_application_agent.offer_links import clean_url, same_offer
from job_application_agent.offer_report import (
    DECISIONS,
    DISCARD_REASONS,
    SCORE_MEANING,
    build_evidence,
    bullets,
    entry_names,
    gap_text,
    message_lines,
    outside_items,
    save_report,
    score_table,
    strength_text,
)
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
    GridError,
    Score,
    load_grid,
    missing_skills,
    score_offer,
    with_best_choices,
)
from job_application_agent.write_profile import WriteError, read_json

# 2: the score holds the version of its grid, `unproven` and `outside` (#117).
# 3: `evidence`, `report`, and the name of the entry of each strength (#101).
# 4: `interface_language`, the one of its texts (#55).
SCHEMA_VERSION = 4
# Two copies of one offer share almost every word; two offers of one company
# share its presentation, but not their missions and requirements.
SAME_OFFER_LIKENESS = 0.8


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
            "gap": tr(" ou ", " or ").join(skill["names"]),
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
    names = entry_names(profile)
    return {
        "schema_version": SCHEMA_VERSION,
        "analysed_on": today.isoformat(),
        "interface_language": current_language(),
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
        "strengths": [
            item | {"name": names.get(item["entry"], item["entry"])}
            for item in facts["strengths"]
        ],
        "gaps": [] if score is None else find_gaps(facts, profile, grid, score),
        "alerts": alerts(facts, profile, offer),
        "message_to_ai": facts["message_to_ai"],
        "decision": None,
        "evidence": build_evidence(facts, profile, grid, today),
        "facts": facts,
    }


# --- The text shown to the user -----------------------------------------------


def render_analysis(analysis: dict[str, Any], folder: Path) -> str:
    """The analysis in Markdown, shown by the skill as it is."""
    company = analysis["company"] or tr("entreprise non précisée", "company not given")
    lines = [f"## {analysis['title']} · {company}", ""]
    if analysis["stop"]:
        reason = STOP_REASONS[analysis["stop"]]
        lines += [
            tr(f"**Analyse arrêtée** : {reason}.", f"**Analysis stopped**: {reason}."),
            "",
            tr(
                "Ni CV ni lettre ne seront générés pour cette offre.",
                "No CV and no letter will be created for this offer.",
            ),
            "",
        ]
    else:
        score = analysis["score"]
        if score["total"] is None:
            lines += [
                tr(
                    "**Correspondance avec l'offre : non calculée**",
                    "**Match with the offer: not computed**",
                ),
                "",
                tr(
                    "L'offre ne cite aucune compétence à comparer avec ton profil.",
                    "The offer names no skill to compare with your profile.",
                ),
                "",
            ]
        else:
            lines += [
                tr(
                    f"**Correspondance avec l'offre : {score['total']}/100**",
                    f"**Match with the offer: {score['total']}/100**",
                ),
                "",
                str(SCORE_MEANING),
                "",
            ]
        lines += score_table(score)
        lines += bullets(
            tr("Hors de la note", "Beside the score"), outside_items(score)
        )
    lines += bullets(
        tr("Points forts", "Strengths"),
        [strength_text(item) for item in analysis["strengths"]],
    )
    lines += bullets(tr("Écarts", "Gaps"), [gap_text(gap) for gap in analysis["gaps"]])
    if any(gap["type"] == "skill" for gap in analysis["gaps"]):
        lines += [
            (
                tr(
                    "Tu as déjà l'une de ces compétences ? Ajoute-la dans la section 6 de "
                    "`user_data/profil.md`, puis relance l'analyse : elle comptera.",
                    "Do you already have one of these skills? Add it in section 6 of "
                    "`user_data/profil.md`, then run the analysis again: it will count.",
                )
            ),
            "",
        ]
    unproven = analysis["score"]["unproven"] if analysis["score"] else []
    if unproven:
        lines += bullets(tr("Compétences à prouver", "Skills to prove"), unproven)
        lines += [
            (
                tr(
                    "Aucune expérience ni aucun projet n'en parle, donc elles comptent "
                    "moins. Si tu les as vraiment utilisées, écris où dans "
                    "`user_data/experiences.md` ou `user_data/projets.md`, puis relance "
                    "l'analyse.",
                    "No position and no project speaks about them, so they count less. If you "
                    "really used them, write where in `user_data/experiences.md` or "
                    "`user_data/projets.md`, then run the analysis again.",
                )
            ),
            "",
        ]
    lines += bullets(
        tr("Alertes, sans effet sur la note", "Alerts, with no effect on the score"),
        analysis["alerts"],
    )
    if analysis["message_to_ai"]:
        lines += [
            tr(
                "**L'offre contient un message pour les IA**",
                "**The offer holds a message for AIs**",
            ),
            "",
        ]
        lines += message_lines(analysis)
    if analysis.get("report"):
        report = (folder / analysis["report"]["file"]).as_posix()
        lines += [
            tr(
                f"Analyse complète, à relire avant un entretien : {report}",
                f"Full analysis, to read again before an interview: {report}",
            ),
            "",
        ]
    path = folder.as_posix()
    return "\n".join([*lines, tr(f"Dossier : {path}", f"Folder: {path}")])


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
        tr(
            f"Cette offre est déjà analysée dans {folder.as_posix()} (décision du "
            f"{decision['date']} : {DECISIONS[decision['choice']]}). Pour l'analyser à "
            "nouveau dans un autre dossier, ajoute --again.",
            f"This offer is already analyzed in {folder.as_posix()} (decision of "
            f"{decision['date']}: {DECISIONS[decision['choice']]}). To analyze it again in "
            "another folder, add --again.",
        )
    )


def read_offer(path: Path = OFFER_PATH) -> str:
    try:
        offer = path.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        raise AnalysisError(
            tr(
                f"Fichier introuvable : {path.as_posix()}",
                f"File not found: {path.as_posix()}",
            )
        ) from None
    except UnicodeDecodeError:
        raise AnalysisError(
            tr(
                f"{path.as_posix()} : fichier illisible. Enregistre-le en UTF-8.",
                f"{path.as_posix()}: unreadable file. Save it in UTF-8.",
            )
        ) from None
    if not offer.strip():
        raise AnalysisError(
            tr(
                f"Le texte de l'offre est vide : {path.as_posix()}",
                f"The text of the offer is empty: {path.as_posix()}",
            )
        )
    return offer


def analyse(again: bool, today: date) -> tuple[dict[str, Any], Path]:
    """Check the facts, then write the folder of the application."""
    if not PROFILE_PATH.is_file():
        raise AnalysisError(
            tr(
                f"{PROFILE_PATH.as_posix()} introuvable : lance d'abord "
                "« uv run read-profile ».",
                f"{PROFILE_PATH.as_posix()} not found: run "
                '"uv run read-profile" first.',
            )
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
            tr(
                f"Faits à corriger dans {OFFER_FACTS_PATH.as_posix()} :\n{listed}",
                f"Facts to correct in {OFFER_FACTS_PATH.as_posix()}:\n{listed}",
            )
        )
    analysis = build_analysis(facts, profile, offer, load_grid(), today)
    folder = choose_folder(offer, facts, today, again)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / OFFER_NAME).write_text(offer, encoding="utf-8")
    path = folder / ANALYSIS_NAME
    former = read_json(path).get("report") if path.is_file() else None
    save_analysis(analysis | {"report": former}, folder)
    return read_json(path), folder


def save_analysis(analysis: dict[str, Any], folder: Path) -> None:
    """Write `analysis.json`, then the report made from it (#101).

    The analysis is written first: a report that cannot be written, such as a
    protected file, never costs the analysis or the decision.
    """
    path = folder / ANALYSIS_NAME
    write_json(analysis, path)
    try:
        report = save_report(analysis, folder, analysis.get("report"))
    except (OSError, UnicodeDecodeError) as error:
        message = tr(
            f"Analyse complète non mise à jour : {error}",
            f"Full analysis not updated: {error}",
        )
        print(message, file=sys.stderr)
        return
    write_json(analysis | {"report": report}, path)


# --- The decision -------------------------------------------------------------


def decide(folder: Path, choice: str, reason: str | None, today: date) -> None:
    """Write the decision of the user. A later one replaces the first."""
    path = folder / ANALYSIS_NAME
    inside = folder.resolve().parent == APPLICATIONS_FOLDER.resolve()
    if not inside or not path.is_file():
        raise AnalysisError(
            tr(
                f"Aucune analyse dans {folder.as_posix()}. Donne un dossier de "
                f"{APPLICATIONS_FOLDER.as_posix()}/.",
                f"No analysis in {folder.as_posix()}. Give a folder of "
                f"{APPLICATIONS_FOLDER.as_posix()}/.",
            )
        )
    analysis = read_json(path)
    if choice == "apply":
        if analysis["stop"]:
            raise AnalysisError(
                tr(
                    f"Impossible de postuler : {STOP_REASONS[analysis['stop']]}.",
                    f"You cannot apply: {STOP_REASONS[analysis['stop']]}.",
                )
            )
        if reason:
            raise AnalysisError(
                tr(
                    "--reason ne sert que pour écarter une offre.",
                    "--reason is only used to discard an offer.",
                )
            )
    analysis["decision"] = {
        "choice": choice,
        "date": today.isoformat(),
        "reason": reason,
    }
    save_analysis(analysis, folder)


# --- Commands -----------------------------------------------------------------


def today_here() -> date:
    return datetime.now().astimezone().date()


def main(argv: list[str] | None = None) -> int:
    """Run `analyse-offer` and return its exit code (0 on success, 1 on error)."""
    use_utf8_output()
    use_interface_language()
    parser = argparse.ArgumentParser(
        prog="analyse-offer",
        description=tr(
            "Note une offre et crée son dossier de candidature.",
            "Scores an offer and creates the folder of its application.",
        ),
    )
    parser.add_argument(
        "--again",
        action="store_true",
        help=tr(
            "analyse à nouveau une offre déjà décidée, dans un autre dossier",
            "analyzes again an offer already decided, in another folder",
        ),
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
    use_interface_language()
    parser = argparse.ArgumentParser(
        prog="decide-offer",
        description=tr(
            "Note ta décision dans l'analyse d'une offre.",
            "Writes your decision in the analysis of an offer.",
        ),
    )
    parser.add_argument(
        "folder",
        type=Path,
        help=tr("dossier de la candidature", "folder of the application"),
    )
    parser.add_argument(
        "choice",
        choices=list(DECISIONS),
        help=tr("apply : postuler ; discard : écarter", "apply or discard"),
    )
    parser.add_argument(
        "--reason",
        choices=list(DISCARD_REASONS),
        help=tr(
            "raison pour écarter l'offre (facultative)",
            "reason to discard the offer (optional)",
        ),
    )
    args = parser.parse_args(argv)
    try:
        decide(args.folder, args.choice, args.reason, today_here())
    except (AnalysisError, WriteError) as error:
        print(error, file=sys.stderr)
        return 1
    reason = f" ({DISCARD_REASONS[args.reason]})" if args.reason else ""
    print(
        tr(
            f"Décision notée : {DECISIONS[args.choice]}{reason}. "
            f"Dossier : {args.folder.as_posix()}",
            f"Decision saved: {DECISIONS[args.choice]}{reason}. "
            f"Folder: {args.folder.as_posix()}",
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
