"""Check and normalize the onboarding answers: `uv run check-answers [--final]`.

The `/init-profil` skill asks the questions of `docs/onboarding.md` and saves
the raw answers in `user_data/work/onboarding_answers.json`. This module checks every
answer, normalizes it (case, spaces, accents of fixed choices) and applies the
special answers, without any AI call (issue #23):

- `passer`, an empty answer or a missing field gives `[À COMPLÉTER]` for a
  required question, and `aucun` for an optional one;
- `ne pas afficher` gives `[NE PAS AFFICHER]`, for LinkedIn, GitHub and the
  field of study only.

Natural answers are accepted, so a clear answer never costs an extra
question (issue #73):

- the final punctuation is ignored: `indifférent.` is `indifférent`;
- `non`, `aucune` and `rien` mean `aucun` for the optional free-text
  questions (6, 7 and 12);
- `non` means `ne pas afficher` for LinkedIn and GitHub (questions 8 and 9).

A successful run prints the summary of every answer, written by Python so
that the skill shows it as it is (issue #82).

An invalid answer is asked again once. The first run lists the invalid
answers and changes nothing. The second run, with `--final`, replaces each
answer that is still invalid by its placeholder, so onboarding never loops.

The command can run again on the file it wrote, when the user corrects an
answer after reading the summary: its own placeholders are kept (issue #123).

Messages are in French for now. English texts are tracked in #55.
"""

import argparse
import json
import sys
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from job_application_agent.console import use_utf8_output
from job_application_agent.paths import ANSWERS_PATH, PROFIL_PATH

SCHEMA_VERSION = 1

TO_COMPLETE = "[À COMPLÉTER]"
HIDDEN = "[NE PAS AFFICHER]"
NONE = "aucun"

CONTRACT_TYPES = ["CDI", "CDD", "freelance", "alternance", "stage"]
REMOTE_CHOICES = ["sur site", "hybride", "full remote", "indifférent"]
AVAILABILITY_CHOICES = ["immédiate", "préavis"]
STYLE_CHOICES = ["posts", "lettres", "les deux", "aucun"]
MISC_TYPES = ["open source", "concours", "centre d'intérêt"]

LINKEDIN_PREFIX = "https://www.linkedin.com/in/"
GITHUB_PREFIX = "https://github.com/"
MAX_ROLES = 3
MAX_ZONES = 5

# Removed at the end of an answer: `indifférent.` is `indifférent`.
FINAL_PUNCTUATION = " .!?;:,…"
# Natural ways to say "nothing" or "no" (issue #73).
NO_WORDS = ["non", "aucun", "aucune", "rien"]


class InvalidAnswer(Exception):
    """An answer that does not match the expected format."""


def simplify(text: str) -> str:
    """Lowercase, remove accents, extra spaces and the final punctuation.

    Used to compare keywords: `Indifférent.` gives `indifferent`.
    """
    without_accents = unicodedata.normalize("NFKD", text)
    without_accents = "".join(
        char for char in without_accents if not unicodedata.combining(char)
    )
    return " ".join(without_accents.casefold().split()).rstrip(FINAL_PUNCTUATION)


def is_keyword(answer: Any, keyword: str) -> bool:
    return isinstance(answer, str) and simplify(answer) == simplify(keyword)


def is_no(answer: Any) -> bool:
    """`non`, `aucun`, `aucune` or `rien`, with any case or final punctuation."""
    return any(is_keyword(answer, word) for word in NO_WORDS)


def is_skipped(answer: Any) -> bool:
    """A missing, empty or `passer` answer, or the placeholder of a former run."""
    if answer is None or answer == [] or answer == {}:
        return True
    return isinstance(answer, str) and (
        answer.strip() in ("", TO_COMPLETE) or is_keyword(answer, "passer")
    )


def is_hidden(answer: Any) -> bool:
    """`ne pas afficher`, or the placeholder that a former run wrote."""
    return is_keyword(answer, "ne pas afficher") or answer == HIDDEN


def text(answer: Any) -> str:
    """A non-empty text, without extra spaces nor final punctuation."""
    if not isinstance(answer, str):
        raise InvalidAnswer
    cleaned = " ".join(answer.split()).rstrip(FINAL_PUNCTUATION)
    if not cleaned:
        raise InvalidAnswer
    return cleaned


def text_list(answer: Any) -> list[str]:
    """A list of texts, given as a JSON list or as a comma-separated text."""
    if isinstance(answer, str):
        answer = answer.split(",")
    if not isinstance(answer, list):
        raise InvalidAnswer
    items = [
        " ".join(item.split()).rstrip(FINAL_PUNCTUATION)
        for item in answer
        if isinstance(item, str)
    ]
    if len(items) != len(answer):
        raise InvalidAnswer
    return [item for item in items if item]


def choice(answer: Any, choices: list[str]) -> str:
    """One of `choices`, written as in the specification."""
    if isinstance(answer, str):
        for option in choices:
            if simplify(answer) == simplify(option):
                return option
    raise InvalidAnswer


# --- One check per field ------------------------------------------------------


def check_target_roles(answer: Any) -> list[str]:
    if is_no(answer):
        # A required question: `non` is not a job title, it is asked again.
        raise InvalidAnswer
    roles = text_list(answer)
    if not 1 <= len(roles) <= MAX_ROLES:
        raise InvalidAnswer
    return roles


def check_contract_types(answer: Any) -> list[str]:
    types = [choice(item, CONTRACT_TYPES) for item in text_list(answer)]
    if not types:
        raise InvalidAnswer
    return list(dict.fromkeys(types))


def check_search_zones(answer: Any) -> list[dict[str, str]]:
    if not isinstance(answer, list) or not 1 <= len(answer) <= MAX_ZONES:
        raise InvalidAnswer
    zones = []
    for zone in answer:
        if not isinstance(zone, dict):
            raise InvalidAnswer
        zones.append(
            {
                "zone": text(zone.get("zone")),
                "cv_location": text(zone.get("cv_location")),
            }
        )
    return zones


def check_url(prefix: str) -> Callable[[Any], str]:
    def check(answer: Any) -> str:
        url = text(answer)
        if not url.startswith(prefix) or len(url) == len(prefix) or " " in url:
            raise InvalidAnswer
        return url

    return check


def check_education_fields(answer: Any) -> list[dict[str, str]]:
    if not isinstance(answer, list):
        raise InvalidAnswer
    entries = []
    for entry in answer:
        if not isinstance(entry, dict):
            raise InvalidAnswer
        field = entry.get("field")
        if is_skipped(field):
            field = TO_COMPLETE
        elif is_hidden(field):
            field = HIDDEN
        else:
            field = text(field)
        entries.append({"school": text(entry.get("school")), "field": field})
    return entries


def check_misc(answer: Any) -> list[dict[str, str]] | str:
    if is_no(answer):
        return NONE
    if not isinstance(answer, list):
        raise InvalidAnswer
    items = []
    for item in answer:
        if not isinstance(item, dict):
            raise InvalidAnswer
        items.append(
            {
                "type": choice(item.get("type"), MISC_TYPES),
                "text_fr": text(item.get("text_fr")),
            }
        )
    return items


def check_free_text(answer: Any) -> str:
    return NONE if is_no(answer) else text(answer)


@dataclass(frozen=True)
class Field:
    """One onboarding question, as defined in docs/onboarding.md."""

    question: int
    required: bool
    check: Callable[[Any], Any]
    expected: str
    can_hide: bool = False


FIELDS: dict[str, Field] = {
    "target_roles": Field(
        question=1,
        required=True,
        check=check_target_roles,
        expected="1 à 3 intitulés séparés par des virgules "
        "(ex. : Data Analyst, Analytics Engineer)",
    ),
    "contract_types": Field(
        question=2,
        required=True,
        check=check_contract_types,
        expected=f"un ou plusieurs parmi {', '.join(CONTRACT_TYPES)} (ex. : CDI)",
    ),
    "search_zones": Field(
        question=3,
        required=True,
        check=check_search_zones,
        expected=f"1 à {MAX_ZONES} zones, chacune avec sa localisation affichée "
        "sur le CV (ex. : Île-de-France → Paris)",
    ),
    "remote": Field(
        question=4,
        required=True,
        check=lambda answer: choice(answer, REMOTE_CHOICES),
        expected=f"un choix parmi {', '.join(REMOTE_CHOICES)} (ex. : hybride)",
    ),
    "availability": Field(
        question=5,
        required=True,
        check=lambda answer: choice(answer, AVAILABILITY_CHOICES),
        expected=f"un choix parmi {', '.join(AVAILABILITY_CHOICES)} (ex. : préavis)",
    ),
    "long_term_ambition": Field(
        question=6,
        required=False,
        check=check_free_text,
        expected="un texte libre, ou aucun (ex. : Data Engineer)",
    ),
    "not_wanted": Field(
        question=7,
        required=False,
        check=check_free_text,
        expected="un texte libre, ou aucun (ex. : postes sans stack technique moderne)",
    ),
    "linkedin_url": Field(
        question=8,
        required=True,
        check=check_url(LINKEDIN_PREFIX),
        expected=f"une adresse qui commence par {LINKEDIN_PREFIX} "
        f"(ex. : {LINKEDIN_PREFIX}prenom-nom)",
        can_hide=True,
    ),
    "github_url": Field(
        question=9,
        required=True,
        check=check_url(GITHUB_PREFIX),
        expected=f"une adresse qui commence par {GITHUB_PREFIX} "
        f"(ex. : {GITHUB_PREFIX}pseudo)",
        can_hide=True,
    ),
    "education_fields": Field(
        question=10,
        required=True,
        check=check_education_fields,
        expected="un domaine d'études par formation (ex. : Data Analyse)",
    ),
    "style_sources": Field(
        question=11,
        required=False,
        check=lambda answer: choice(answer, STYLE_CHOICES),
        expected=f"un choix parmi {', '.join(STYLE_CHOICES)} (ex. : posts)",
    ),
    "misc": Field(
        question=12,
        required=False,
        check=check_misc,
        expected=f"un ou plusieurs éléments, de type {', '.join(MISC_TYPES)}, ou aucun "
        "(ex. : centre d'intérêt : Randonnée)",
    ),
}


def check_answers(
    raw: dict[str, Any], final: bool = False
) -> tuple[dict[str, Any], list[str]]:
    """Return the normalized answers and the list of invalid fields.

    With `final=True`, an invalid answer is replaced by its placeholder and
    the list of invalid fields is empty. Unknown fields are left out.
    """
    answers: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "interface_language": "fr",
    }
    invalid = []
    for key, field in FIELDS.items():
        placeholder = TO_COMPLETE if field.required else NONE
        answer = raw.get(key)
        if is_skipped(answer):
            answers[key] = [] if key == "education_fields" else placeholder
        elif field.can_hide and (is_hidden(answer) or is_keyword(answer, "non")):
            answers[key] = HIDDEN
        else:
            try:
                if is_hidden(answer):
                    # Only allowed for LinkedIn, GitHub and the field of study.
                    raise InvalidAnswer
                answers[key] = field.check(answer)
            except InvalidAnswer:
                if final:
                    answers[key] = [] if key == "education_fields" else placeholder
                else:
                    invalid.append(key)
    return answers, invalid


def problems_message(invalid: list[str]) -> str:
    """List the questions to ask again, with the expected format."""
    lines = ["Réponses à redemander (une seule fois) :"]
    for key in invalid:
        field = FIELDS[key]
        lines.append(f"- Question {field.question} ({key}) : attendu {field.expected}")
    return "\n".join(lines)


# Short French labels of the summary table, in the order of the questions.
LABELS: dict[str, str] = {
    "target_roles": "Postes visés",
    "contract_types": "Types de contrat",
    "search_zones": "Zones de recherche",
    "remote": "Télétravail",
    "availability": "Disponibilité",
    "long_term_ambition": "Ambition à long terme",
    "not_wanted": "Postes ou entreprises à éviter",
    "linkedin_url": "LinkedIn",
    "github_url": "GitHub",
    "education_fields": "Domaine d'études",
    "style_sources": "Style d'écriture",
    "misc": "Divers",
}


def cell(value: str) -> str:
    """A value safe for one cell of a Markdown table."""
    return " ".join(value.split()).replace("|", "\\|")


def shown(key: str, value: Any) -> str:
    """The saved value of one answer, as shown in the summary.

    Placeholders (`[À COMPLÉTER]`, `[NE PAS AFFICHER]`, `aucun`) are shown
    as they are. Several items share one cell, separated by « ; ».
    """
    if isinstance(value, str):
        return value
    if not value:
        return NONE
    if key == "search_zones":
        items = [f"{zone['zone']} → {zone['cv_location']}" for zone in value]
    elif key == "education_fields":
        items = [f"{entry['school']} : {entry['field']}" for entry in value]
    elif key == "misc":
        items = [f"{item['type']} : {item['text_fr']}" for item in value]
    else:
        return ", ".join(value)
    return " ; ".join(items)


def to_complete(answers: dict[str, Any]) -> list[str]:
    """The answers to complete later in `profil.md`, by their French label."""
    labels = [LABELS[key] for key in FIELDS if answers[key] == TO_COMPLETE]
    labels += [
        f"{LABELS['education_fields'].lower()} ({entry['school']})"
        for entry in answers["education_fields"]
        if entry["field"] == TO_COMPLETE
    ]
    return labels


def summary(answers: dict[str, Any]) -> str:
    """The summary shown at the end of a successful run (issue #82).

    Written by Python, so that the `/init-profil` skill shows it as it is:
    the same answers always give the same text, word for word.
    """
    lines = [
        "Récapitulatif de tes réponses :",
        "",
        "| # | Question | Ta réponse |",
        "|---|---|---|",
    ]
    for key, field in FIELDS.items():
        value = cell(shown(key, answers[key]))
        lines.append(f"| {field.question} | {LABELS[key]} | {value} |")
    lines.append("")
    missing = to_complete(answers)
    if missing:
        lines.append(
            f"À compléter plus tard dans {PROFIL_PATH.as_posix()} : "
            f"{', '.join(missing)}."
        )
    lines.append(f"Écrit dans {ANSWERS_PATH.as_posix()}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    """Run the command and return its exit code (0 on success, 1 otherwise)."""
    use_utf8_output()
    parser = argparse.ArgumentParser(
        prog="check-answers",
        description="Vérifie et normalise les réponses de l'onboarding.",
    )
    parser.add_argument(
        "--final",
        action="store_true",
        help="remplace chaque réponse encore invalide par sa valeur par défaut",
    )
    args = parser.parse_args(argv)

    try:
        raw = json.loads(ANSWERS_PATH.read_text(encoding="utf-8"))
    except FileNotFoundError:
        print(f"Aucune réponse trouvée : {ANSWERS_PATH.as_posix()}", file=sys.stderr)
        return 1
    except json.JSONDecodeError:
        raw = None
    if not isinstance(raw, dict):
        print(
            f"Le fichier de réponses n'est pas un objet JSON valide : "
            f"{ANSWERS_PATH.as_posix()}",
            file=sys.stderr,
        )
        return 1

    answers, invalid = check_answers(raw, final=args.final)
    if invalid:
        print(problems_message(invalid), file=sys.stderr)
        return 1

    ANSWERS_PATH.write_text(
        json.dumps(answers, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(summary(answers))
    return 0


if __name__ == "__main__":
    sys.exit(main())
