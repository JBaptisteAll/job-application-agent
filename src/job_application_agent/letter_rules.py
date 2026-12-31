"""The cover letter rules of the user (issues #62 and #28).

`user_data/regles_lettre.md` holds the tastes of the user: forbidden
expressions, length, style, structure, and their own rules. Python creates it
once from the default file of the repository and never changes it. The format
and the priorities are defined in `docs/letter-rules.md`.

This module reads the file, then looks in a letter for what can be checked
without any AI call: forbidden expressions, connectors at the start of a
paragraph, length, sentences in a row starting with "Je" or "I". What it finds
are **alerts**: the AI corrects the letter once, and the user decides for the
rest. A wrong line of the file is skipped and listed, never blocking.

`uv run letter-guide fr` (or `en`) creates the file when it is missing, then
shows the rules that apply to a letter, for the AI to read before writing: the
structure that wins, the style, the portrait, the forbidden expressions.
"""

import argparse
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

from job_application_agent.console import use_utf8_output
from job_application_agent.language import (
    Text,
    current_language,
    tr,
    use_interface_language,
)
from job_application_agent.paths import LETTER_RULES_PATH, PROFILE_PATH
from job_application_agent.profile_reader import normalized
from job_application_agent.write_profile import WriteError, read_json

TEMPLATES = Path(__file__).parent / "templates"
# One file per interface language: the user gets the one they can read (#55).
DEFAULT_RULES_PATHS = {
    "fr": TEMPLATES / "regles_lettre.md",
    "en": TEMPLATES / "regles_lettre_en.md",
}

# Default structures of former versions, as lists of rules. When the default
# file changes, add its former section 3 here: a file created before the
# change must not be taken for a file edited by the user.
FORMER_STRUCTURES: list[list[str]] = []

SETTINGS = {
    "min_words": Text("Nombre de mots minimum", "Minimum number of words"),
    "max_words": Text("Nombre de mots maximum", "Maximum number of words"),
    "max_first_person": Text(
        "Phrases de suite commençant par « Je » ou « I »",
        'Sentences in a row starting with "Je" or "I"',
    ),
}
DEFAULT_SETTINGS = {"min_words": 300, "max_words": 400, "max_first_person": 1}

_FIRST_PERSON = re.compile(r"(?:je\s|j'|i\s|i')")
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")
_PORTRAIT_STRUCTURE = re.compile(
    r"\*\*\s*(?:Structure d['’]une lettre|Structure of a letter)\s*\*\*\s*:\s*(.+?)\s*(?=\n\s*-?\s*\*\*|\Z)",
    re.IGNORECASE | re.DOTALL,
)


class RulesError(Exception):
    """The rules file cannot be read: a plain message for the user."""


@dataclass
class LetterRules:
    """The rules of the user, as read from their file."""

    # Forbidden expressions, by language of the letter.
    forbidden: dict[str, list[str]] = field(
        default_factory=lambda: {"fr": [], "en": []}
    )
    # Forbidden at the start of a paragraph only, in both languages.
    openers: list[str] = field(default_factory=list)
    settings: dict[str, int] = field(default_factory=lambda: dict(DEFAULT_SETTINGS))
    style: list[str] = field(default_factory=list)
    structure: list[str] = field(default_factory=list)
    own_rules: list[str] = field(default_factory=list)
    # Lines skipped and wrong values, for the user.
    warnings: list[str] = field(default_factory=list)


# --- Reading the file -----------------------------------------------------------------


def ensure_rules_file(path: Path = LETTER_RULES_PATH) -> bool:
    """Create the file of the user when it is missing. True when created."""
    if path.exists():
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(DEFAULT_RULES_PATHS[current_language()].read_bytes())
    return True


def _read_setting(line: str, rules: LetterRules, found: set[str], where: str) -> None:
    """One row of the table of settings."""
    cells = [cell.strip() for cell in line.strip("|").split("|")]
    if set("".join(cells)) <= set("-: ") or normalized(cells[0]) in (
        "reglage",
        "setting",
    ):
        return
    labels = {
        normalized(label): key
        for key, text in SETTINGS.items()
        for label in text.versions()
    }
    key = labels.get(normalized(cells[0]))
    if key is None:
        rules.warnings.append(
            tr(
                f"{where} : réglage inconnu « {cells[0]} »",
                f'{where}: unknown setting "{cells[0]}"',
            )
        )
        return
    found.add(key)
    value = cells[1] if len(cells) > 1 else ""
    if re.fullmatch(r"[0-9]+", value):
        rules.settings[key] = int(value)
    else:
        rules.warnings.append(
            tr(
                f"{where} : « {value} » n'est pas un nombre, {DEFAULT_SETTINGS[key]} "
                "est utilisé",
                f'{where}: "{value}" is not a number, {DEFAULT_SETTINGS[key]} is used',
            )
        )


def _add_rule(rule: str, section: str, heading: str, rules: LetterRules) -> None:
    if section == "1":
        if heading.startswith(("au debut", "at the start")):
            rules.openers.append(rule)
        elif heading.startswith(("en anglais", "in english")):
            rules.forbidden["en"].append(rule)
        elif heading.startswith(("en francais", "in french")):
            rules.forbidden["fr"].append(rule)
        else:
            # Under no known title: forbidden in both languages.
            rules.forbidden["fr"].append(rule)
            rules.forbidden["en"].append(rule)
    elif section == "2":
        rules.style.append(rule)
    elif section == "3":
        rules.structure.append(rule)
    else:
        rules.own_rules.append(rule)


def parse_rules(text: str) -> LetterRules:
    """Read the four sections. They are found by their number."""
    rules = LetterRules()
    section, heading = "", ""
    found: set[str] = set()
    for number, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        where = tr(f"ligne {number}", f"line {number}")
        title = re.match(r"(#+)\s*(.*)", line)
        if title:
            if len(title[1]) == 2:
                match = re.match(r"([1-4])\b", title[2])
                section, heading = (match[1] if match else ""), ""
                if not match:
                    rules.warnings.append(
                        tr(
                            f"{where} : rubrique inconnue « {title[2]} »",
                            f'{where}: unknown section "{title[2]}"',
                        )
                    )
            elif len(title[1]) > 2:
                heading = normalized(title[2])
        elif not line or line.startswith(("> ", ">")) or not section:
            continue
        elif section == "2" and line.startswith("|"):
            _read_setting(line, rules, found, where)
        elif re.match(r"[-*]\s+\S", line):
            rule = " ".join(line[1:].split())
            if not rule.strip("* "):
                rules.warnings.append(
                    tr(f"{where} : règle vide ignorée", f"{where}: empty rule ignored")
                )
                continue
            _add_rule(rule, section, heading, rules)
        elif line != "-":
            rules.warnings.append(
                tr(
                    f"{where} : ligne ignorée, une règle commence par « - »",
                    f'{where}: line ignored, a rule starts with "-"',
                )
            )
    rules.warnings += [
        tr(
            f"réglage manquant « {label} », {DEFAULT_SETTINGS[key]} est utilisé",
            f'missing setting "{label}", {DEFAULT_SETTINGS[key]} is used',
        )
        for key, label in SETTINGS.items()
        if key not in found
    ]
    if rules.settings["min_words"] > rules.settings["max_words"]:
        rules.warnings.append(
            tr(
                "le nombre de mots minimum dépasse le maximum",
                "the minimum number of words is above the maximum",
            )
        )
    return rules


def read_rules(path: Path = LETTER_RULES_PATH) -> LetterRules:
    """The rules of the user. Their file must exist (`ensure_rules_file`)."""
    try:
        # utf-8-sig: the Windows Notepad may add a mark at the start.
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError):
        raise RulesError(
            tr(
                f"{path.as_posix()} est illisible. Enregistre-le en UTF-8, ou supprime-le "
                "pour qu'il soit recréé.",
                f"{path.as_posix()} is unreadable. Save it in UTF-8, or delete it so that "
                "it is created again.",
            )
        ) from None
    return parse_rules(text)


# --- Which structure wins -------------------------------------------------------------


def default_structure(language: str | None = None) -> list[str]:
    path = DEFAULT_RULES_PATHS[language or current_language()]
    return parse_rules(path.read_text(encoding="utf-8")).structure


def is_edited(structure: list[str]) -> bool:
    """The user changed section 3. An empty one is not an edited one."""

    def key(rules: list[str]) -> list[str]:
        return [normalized(rule) for rule in rules]

    published = [*map(default_structure, DEFAULT_RULES_PATHS), *FORMER_STRUCTURES]
    return bool(structure) and key(structure) not in map(key, published)


def letter_structure(rules: LetterRules, portrait: str | None) -> list[str]:
    """The structure to follow: an edited one, the portrait, or the default."""
    if is_edited(rules.structure):
        return rules.structure
    match = _PORTRAIT_STRUCTURE.search(portrait or "")
    if match:
        return [" ".join(match[1].split())]
    return rules.structure or default_structure()


# --- Checking a letter ----------------------------------------------------------------


def expression_pattern(expression: str) -> re.Pattern[str]:
    """`passion*` matches any ending, any other expression whole words only."""
    text = normalized(expression)
    ending = r"\w*" if text.endswith("*") else r"(?!\w)"
    return re.compile(rf"(?<!\w){re.escape(text.rstrip('* '))}{ending}")


def without_names(text: str, names: list[str]) -> str:
    """`text` without the company and the title of the position.

    "Passion Voyages" may be the name of the company, and "Snowflake" a word
    of the title: the letter must be able to write them.
    """
    for name in sorted(filter(None, names), key=len, reverse=True):
        text = re.sub(
            rf"(?<!\w){re.escape(name)}(?!\w)", " ", text, flags=re.IGNORECASE
        )
    return text


def sentences(paragraph: str) -> list[str]:
    return [part for part in _SENTENCE_END.split(paragraph.strip()) if part]


def count_words(texts: list[str]) -> int:
    """The words between spaces. A sign alone (`:`, `«`) is not a word."""
    return sum(1 for text in texts for word in text.split() if re.search(r"\w", word))


def check_rules(
    body: list[str],
    conclusion: str,
    language: str,
    rules: LetterRules,
    names: list[str],
) -> list[str]:
    """The rules of the user that the letter does not respect.

    `names` are the company and the title of the position, never counted as
    forbidden expressions. A letter under the minimum length gives no alert.
    """
    alerts = []
    for number, paragraph in enumerate(body, start=1):
        for sentence in sentences(paragraph):
            compared = normalized(without_names(sentence, names))
            alerts += [
                tr(
                    f"expression interdite « {expression} » : « {sentence} »",
                    f'forbidden expression "{expression}": "{sentence}"',
                )
                for expression in dict.fromkeys(rules.forbidden[language])
                if expression_pattern(expression).search(compared)
            ]
        start = normalized(paragraph)
        alerts += [
            tr(
                f"le paragraphe {number} commence par « {opener} »",
                f'paragraph {number} starts with "{opener}"',
            )
            for opener in dict.fromkeys(rules.openers)
            if expression_pattern(opener).match(start)
        ]
    limit = rules.settings["max_first_person"]
    for paragraph in body:
        row = 0
        for sentence in sentences(paragraph):
            first_person = _FIRST_PERSON.match(normalized(sentence).lstrip('«" '))
            row = row + 1 if first_person else 0
            if row == limit + 1:
                alerts.append(
                    tr(
                        f"plus de {limit} phrase(s) de suite commençant par « Je » ou "
                        f"« I » : « {sentence} »",
                        f'more than {limit} sentence(s) in a row starting with "Je" or "I": '
                        f'"{sentence}"',
                    )
                )
    words, maximum = count_words([*body, conclusion]), rules.settings["max_words"]
    if words > maximum:
        alerts.append(
            tr(
                f"{words} mots, {maximum} au maximum",
                f"{words} words, {maximum} at most",
            )
        )
    return alerts


# --- The guide for the AI -------------------------------------------------------------


def render_guide(rules: LetterRules, portrait: str | None, language: str) -> str:
    """The rules that apply to a letter in `language`, and nothing else."""

    def section(title: str, items: list[str]) -> list[str]:
        return [f"## {title}", "", *(f"- {item}" for item in items), ""]

    settings = rules.settings
    lines = section("Structure", letter_structure(rules, portrait))
    length = tr(
        f"{settings['min_words']} à {settings['max_words']} mots, conclusion "
        "comprise ; moins si les faits manquent, jamais de remplissage",
        f"{settings['min_words']} to {settings['max_words']} words, conclusion "
        "included; fewer when facts are missing, never any filler",
    )
    first_person = tr(
        f"{settings['max_first_person']} phrase(s) de suite au maximum commençant "
        "par « Je » ou « I »",
        f"{settings['max_first_person']} sentence(s) in a row at most starting with "
        '"Je" or "I"',
    )
    lines += section(tr("Longueur", "Length"), [length, first_person])
    if rules.style:
        lines += section("Style", rules.style)
    if rules.own_rules:
        lines += section(
            tr("Règles et phrases de l'utilisateur", "Rules and sentences of the user"),
            rules.own_rules,
        )
    style = _PORTRAIT_STRUCTURE.sub("", portrait or "")
    style = "\n".join(line for line in style.splitlines() if line.strip(" -"))
    if style:
        lines += [tr("## Portrait de style", "## Style portrait"), "", style, ""]
    if rules.forbidden[language]:
        lines += section(
            tr("Expressions interdites", "Forbidden expressions"),
            [", ".join(rules.forbidden[language])],
        )
    if rules.openers:
        lines += section(
            tr(
                "Interdits au début d'un paragraphe",
                "Forbidden at the start of a paragraph",
            ),
            [", ".join(rules.openers)],
        )
    return "\n".join(lines).rstrip()


def main(argv: list[str] | None = None) -> int:
    """Run `letter-guide` and return its exit code (0 on success, 1 on error)."""
    use_utf8_output()
    use_interface_language()
    parser = argparse.ArgumentParser(
        prog="letter-guide",
        description=tr(
            "Montre les règles d'écriture à suivre pour une lettre.",
            "Shows the writing rules to follow for a letter.",
        ),
    )
    parser.add_argument(
        "language",
        choices=["fr", "en"],
        help=tr("langue de l'offre", "language of the offer"),
    )
    language = parser.parse_args(argv).language
    try:
        profile = read_json(PROFILE_PATH)
        created = ensure_rules_file()
        rules = read_rules()
    except (RulesError, WriteError) as error:
        print(error, file=sys.stderr)
        return 1
    if created:
        path = LETTER_RULES_PATH.as_posix()
        print(tr(f"Fichier créé : {path}\n", f"File created: {path}\n"))
    print(render_guide(rules, profile["style"]["style_portrait"], language))
    return 0


if __name__ == "__main__":
    sys.exit(main())
