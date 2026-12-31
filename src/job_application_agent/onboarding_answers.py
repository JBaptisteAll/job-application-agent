"""Check and normalize the onboarding answers: `uv run check-answers [--final]`.

The `/init-profil` skill asks the questions of `docs/onboarding.md` and saves
the raw answers in `user_data/work/onboarding_answers.json`. This module checks every
answer, normalizes it (case, spaces, accents of fixed choices) and applies the
special answers, without any AI call (issue #23):

- `passer` or `skip`, an empty answer or a missing field gives `[INCOMPLETE]`
  for a required question, and `N/A` for an optional one;
- `ne pas afficher` or `do not show` gives `[INVISIBLE]`, for LinkedIn, GitHub
  and the field of study only.

Every answer is accepted in French and in English, whatever the interface
language (issue #55). A choice is saved with its French word, the only one the
next steps know: `hybrid` is saved as `hybride`, and shown as `hybrid`.

Natural answers are accepted, so a clear answer never costs an extra
question (issue #73):

- the final punctuation is ignored: `indifférent.` is `indifférent`;
- `non`, `aucune`, `rien`, `no`, `none` and `nothing` mean `N/A` for the
  optional free-text questions (6, 7 and 12);
- `non` and `no` mean `ne pas afficher` for LinkedIn and GitHub (questions 8
  and 9).

A successful run prints the summary of every answer, written by Python so
that the skill shows it as it is (issue #82).

An invalid answer is asked again once. The first run lists the invalid
answers and changes nothing. The second run, with `--final`, replaces each
answer that is still invalid by its placeholder, so onboarding never loops.

The command can run again on the file it wrote, when the user corrects an
answer after reading the summary: its own placeholders are kept (issue #123).
"""

import argparse
import json
import sys
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from job_application_agent.console import use_utf8_output
from job_application_agent.labels import (
    CHOICES,
    choice_name,
    choice_names,
    choice_value,
    colon,
)
from job_application_agent.language import (
    Text,
    current_language,
    tr,
    use_interface_language,
)
from job_application_agent.markers import FORMS, HIDDEN, NONE, TO_COMPLETE
from job_application_agent.paths import ANSWERS_PATH, PROFIL_PATH

SCHEMA_VERSION = 1

CONTRACT_TYPES = list(CHOICES["contract_types"])
REMOTE_CHOICES = list(CHOICES["remote"])
# The answer of question 11 when the user wants no style portrait.
NO_STYLE = "aucun"

LINKEDIN_PREFIX = "https://www.linkedin.com/in/"
GITHUB_PREFIX = "https://github.com/"
MAX_ROLES = 3
MAX_ZONES = 5

# Removed at the end of an answer: `indifférent.` is `indifférent`.
FINAL_PUNCTUATION = " .!?;:,…"
# Natural ways to say "nothing" or "no" (issue #73).
NO_WORDS = ["non", "aucun", "aucune", "rien", "no", "none", "nothing", NONE]
SKIP_WORDS = ["passer", "skip"]
HIDE_WORDS = ["ne pas afficher", "do not show"]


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


def is_keyword(answer: Any, *keywords: str) -> bool:
    return isinstance(answer, str) and simplify(answer) in map(simplify, keywords)


def is_no(answer: Any) -> bool:
    """`non`, `aucun`, `none`…, with any case or final punctuation."""
    return is_keyword(answer, *NO_WORDS)


def is_skipped(answer: Any) -> bool:
    """A missing, empty or `passer` answer, or the placeholder of a former run."""
    if answer is None or answer == [] or answer == {}:
        return True
    return isinstance(answer, str) and (
        not answer.strip() or is_keyword(answer, *SKIP_WORDS, *FORMS[TO_COMPLETE])
    )


def is_hidden(answer: Any) -> bool:
    """`ne pas afficher`, or the placeholder that a former run wrote."""
    return is_keyword(answer, *HIDE_WORDS, *FORMS[HIDDEN])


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


def choice(answer: Any, key: str) -> str:
    """One of the choices of a question, given in French or in English."""
    value = choice_value(key, answer) if isinstance(answer, str) else None
    if value is None:
        raise InvalidAnswer
    return value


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
    types = [choice(item, "contract_types") for item in text_list(answer)]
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
    """The items, each with its text in the interface language."""
    key = f"text_{current_language()}"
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
                "type": choice(item.get("type"), "misc_type"),
                key: text(item.get(key)),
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
    expected: Text
    can_hide: bool = False


CONTRACTS = choice_names("contract_types")
REMOTE = choice_names("remote")
AVAILABILITY = choice_names("availability")
STYLES = choice_names("style_sources")
MISC = choice_names("misc_type")

FIELDS: dict[str, Field] = {
    "target_roles": Field(
        question=1,
        required=True,
        check=check_target_roles,
        expected=Text(
            "1 à 3 intitulés séparés par des virgules (ex. : Data Analyst, Analytics Engineer)",
            "1 to 3 job titles separated by commas (e.g. Data Analyst, Analytics Engineer)",
        ),
    ),
    "contract_types": Field(
        question=2,
        required=True,
        check=check_contract_types,
        expected=Text(
            f"un ou plusieurs parmi {CONTRACTS.fr} (ex. : CDI)",
            f"one or more among {CONTRACTS.en} (e.g. permanent)",
        ),
    ),
    "search_zones": Field(
        question=3,
        required=True,
        check=check_search_zones,
        expected=Text(
            f"1 à {MAX_ZONES} zones, chacune avec sa localisation affichée sur le CV (ex. : Île-de-France → Paris)",
            f"1 to {MAX_ZONES} areas, each with the location shown on the CV (e.g. Île-de-France → Paris)",
        ),
    ),
    "remote": Field(
        question=4,
        required=True,
        check=lambda answer: choice(answer, "remote"),
        expected=Text(
            f"un choix parmi {REMOTE.fr} (ex. : hybride)",
            f"one choice among {REMOTE.en} (e.g. hybrid)",
        ),
    ),
    "availability": Field(
        question=5,
        required=True,
        check=lambda answer: choice(answer, "availability"),
        expected=Text(
            f"un choix parmi {AVAILABILITY.fr} (ex. : préavis)",
            f"one choice among {AVAILABILITY.en} (e.g. notice period)",
        ),
    ),
    "long_term_ambition": Field(
        question=6,
        required=False,
        check=check_free_text,
        expected=Text(
            "un texte libre, ou aucun (ex. : Data Engineer)",
            "free text, or none (e.g. Data Engineer)",
        ),
    ),
    "not_wanted": Field(
        question=7,
        required=False,
        check=check_free_text,
        expected=Text(
            "un texte libre, ou aucun (ex. : postes sans stack technique moderne)",
            "free text, or none (e.g. jobs without a modern tech stack)",
        ),
    ),
    "linkedin_url": Field(
        question=8,
        required=True,
        check=check_url(LINKEDIN_PREFIX),
        expected=Text(
            f"une adresse qui commence par {LINKEDIN_PREFIX} (ex. : {LINKEDIN_PREFIX}prenom-nom)",
            f"an address that starts with {LINKEDIN_PREFIX} (e.g. {LINKEDIN_PREFIX}first-last)",
        ),
        can_hide=True,
    ),
    "github_url": Field(
        question=9,
        required=True,
        check=check_url(GITHUB_PREFIX),
        expected=Text(
            f"une adresse qui commence par {GITHUB_PREFIX} (ex. : {GITHUB_PREFIX}pseudo)",
            f"an address that starts with {GITHUB_PREFIX} (e.g. {GITHUB_PREFIX}username)",
        ),
        can_hide=True,
    ),
    "education_fields": Field(
        question=10,
        required=True,
        check=check_education_fields,
        expected=Text(
            "un domaine d'études par formation (ex. : Data Analyse)",
            "one field of study per education entry (e.g. Data Analysis)",
        ),
    ),
    "style_sources": Field(
        question=11,
        required=False,
        check=lambda answer: choice(answer, "style_sources"),
        expected=Text(
            f"un choix parmi {STYLES.fr} (ex. : posts)",
            f"one choice among {STYLES.en} (e.g. posts)",
        ),
    ),
    "misc": Field(
        question=12,
        required=False,
        check=check_misc,
        expected=Text(
            f"un ou plusieurs éléments, de type {MISC.fr}, ou aucun (ex. : centre d'intérêt : Randonnée)",
            f"one or more items, of type {MISC.en}, or none (e.g. interest: Hiking)",
        ),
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
        "interface_language": current_language(),
    }
    invalid = []
    for key, field in FIELDS.items():
        placeholder = TO_COMPLETE if field.required else NONE
        if key == "style_sources":
            placeholder = NO_STYLE
        answer = raw.get(key)
        if is_skipped(answer):
            answers[key] = [] if key == "education_fields" else placeholder
        elif field.can_hide and (is_hidden(answer) or is_keyword(answer, "non", "no")):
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
    lines = [
        tr(
            "Réponses à redemander (une seule fois) :",
            "Answers to ask again (once only):",
        )
    ]
    for key in invalid:
        field = FIELDS[key]
        lines.append(
            tr(
                f"- Question {field.question} ({key}) : attendu {field.expected}",
                f"- Question {field.question} ({key}): expected {field.expected}",
            )
        )
    return "\n".join(lines)


# Short labels of the summary table, in the order of the questions.
LABELS: dict[str, Text] = {
    "target_roles": Text("Postes visés", "Target roles"),
    "contract_types": Text("Types de contrat", "Contract types"),
    "search_zones": Text("Zones de recherche", "Search areas"),
    "remote": Text("Télétravail", "Remote work"),
    "availability": Text("Disponibilité", "Availability"),
    "long_term_ambition": Text("Ambition à long terme", "Long-term ambition"),
    "not_wanted": Text("Postes ou entreprises à éviter", "Jobs or companies to avoid"),
    "linkedin_url": Text("LinkedIn", "LinkedIn"),
    "github_url": Text("GitHub", "GitHub"),
    "education_fields": Text("Domaine d'études", "Field of study"),
    "style_sources": Text("Style d'écriture", "Writing style"),
    "misc": Text("Divers", "Other"),
}


def cell(value: str) -> str:
    """A value safe for one cell of a Markdown table."""
    return " ".join(value.split()).replace("|", "\\|")


def shown(key: str, value: Any) -> str:
    """The saved value of one answer, as shown in the summary.

    Placeholders (`[INCOMPLETE]`, `[INVISIBLE]`, `N/A`) are shown as they
    are, and choices in the interface language. Several items share one cell,
    separated by a semicolon.
    """
    if isinstance(value, str):
        return choice_name(key, value) if key in CHOICES else value
    if not value:
        return NONE
    if key == "search_zones":
        items = [f"{zone['zone']} → {zone['cv_location']}" for zone in value]
    elif key == "education_fields":
        items = [f"{entry['school']}{colon()}{entry['field']}" for entry in value]
    elif key == "misc":
        name = f"text_{current_language()}"
        items = [
            f"{choice_name('misc_type', item['type'])}{colon()}{item[name]}"
            for item in value
        ]
    elif key in CHOICES:
        return ", ".join(choice_name(key, item) for item in value)
    else:
        return ", ".join(value)
    return tr(" ; ", "; ").join(items)


def to_complete(answers: dict[str, Any]) -> list[str]:
    """The answers to complete later in `profil.md`, by their label."""
    labels = [str(LABELS[key]) for key in FIELDS if answers[key] == TO_COMPLETE]
    labels += [
        f"{str(LABELS['education_fields']).lower()} ({entry['school']})"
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
        tr("Récapitulatif de tes réponses :", "Summary of your answers:"),
        "",
        tr("| # | Question | Ta réponse |", "| # | Question | Your answer |"),
        "|---|---|---|",
    ]
    for key, field in FIELDS.items():
        value = cell(shown(key, answers[key]))
        lines.append(f"| {field.question} | {LABELS[key]} | {value} |")
    lines.append("")
    missing = to_complete(answers)
    if missing:
        lines.append(
            tr(
                f"À compléter plus tard dans {PROFIL_PATH.as_posix()} : "
                f"{', '.join(missing)}.",
                f"To complete later in {PROFIL_PATH.as_posix()}: {', '.join(missing)}.",
            )
        )
    path = ANSWERS_PATH.as_posix()
    lines.append(tr(f"Écrit dans {path}", f"Written in {path}"))
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    """Run the command and return its exit code (0 on success, 1 otherwise)."""
    use_utf8_output()
    use_interface_language()
    parser = argparse.ArgumentParser(
        prog="check-answers",
        description=tr(
            "Vérifie et normalise les réponses de l'onboarding.",
            "Checks and normalizes the answers of the onboarding.",
        ),
    )
    parser.add_argument(
        "--final",
        action="store_true",
        help=tr(
            "remplace chaque réponse encore invalide par sa valeur par défaut",
            "replaces each answer still invalid with its default value",
        ),
    )
    args = parser.parse_args(argv)

    try:
        raw = json.loads(ANSWERS_PATH.read_text(encoding="utf-8"))
    except FileNotFoundError:
        path = ANSWERS_PATH.as_posix()
        print(
            tr(f"Aucune réponse trouvée : {path}", f"No answer found: {path}"),
            file=sys.stderr,
        )
        return 1
    except json.JSONDecodeError:
        raw = None
    if not isinstance(raw, dict):
        print(
            tr(
                "Le fichier de réponses n'est pas un objet JSON valide : ",
                "The file of the answers is not a valid JSON object: ",
            )
            + ANSWERS_PATH.as_posix(),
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
