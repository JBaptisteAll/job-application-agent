"""List what the profile files still miss: `uv run check-ready` (issue #25).

Before a CV is generated (milestone 5), the agent reads `profil.md`,
`experiences.md` and `projets.md` and lists what would make the CV better:

- a file that does not exist yet;
- a file not reviewed yet (`reviewed: false` at the top);
- a `[INCOMPLETE]` left: the value is not shown on the CV;
- a `[XX ?]` left: the bullet point is left out of the CV;
- a style portrait left empty in section 12 of `profil.md` (issue #76):
  cover letters then use a neutral professional style.

This check **never blocks**. A user trying the tool for the first time must
get a CV without spending hours on the files first: each gap comes with an
advice that says what the user gains by fixing it, and the line where to
look. A placeholder never ends up in a CV: the generation leaves the value
or the point out.

`/candidature` shows a short version of this list at its first step, printed by
`read-profile`, and repeats in its final summary that the profile is not
reviewed (issue #107).

The "About this file" text at the top of each file mentions the
placeholders to explain them: lines starting with `>` are skipped.

Messages are in French for now. English texts are tracked in #55.
"""

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path

from job_application_agent.console import use_utf8_output
from job_application_agent.labels import label_key
from job_application_agent.markers import (
    MISSING_FIGURE,
    TO_COMPLETE,
    has_placeholder,
    is_marked,
)
from job_application_agent.paths import PROFIL_PATH
from job_application_agent.write_profile import OUTPUTS

PROFILE_FILES = list(OUTPUTS)

ADVICE_MISSING_FILE = "Lance /init-profil pour créer tes fichiers de profil."
ADVICE_NOT_REVIEWED = (
    "Relis-le en français et en anglais, puis passe « reviewed: false » à "
    "« reviewed: true » tout en haut du fichier. Un profil relu donne des CV "
    "plus justes."
)
ADVICE_TO_COMPLETE = (
    "Ces valeurs n'apparaissent pas sur tes CV tant qu'elles sont vides : "
    "complète-les pour des CV plus complets."
)
ADVICE_FIGURE = (
    "Ces points sont retirés de tes CV : ajoute le vrai chiffre, ou réécris "
    "le point sans chiffre. Un résultat chiffré rend un CV plus convaincant."
)

ADVICE_PORTRAIT = (
    "Tes lettres de motivation suivent un style professionnel neutre. Pour "
    "qu'elles te ressemblent, dépose tes anciennes lettres (PDF ou DOCX) dans "
    "user_data/cover_letters/, ou écris toi-même quelques lignes sur ton style "
    "à la place du [INCOMPLETE]."
)

MISSING_FILE = "fichier absent"
NOT_REVIEWED = "pas encore relu"
PORTRAIT_TITLE = re.compile(r"###\s+(?P<label>[^<]+)")

# Line numbers shown for one placeholder, so the message stays short.
MAX_LINES_SHOWN = 5


@dataclass(frozen=True)
class Gap:
    """Something missing in a profile file, with what to do about it."""

    file: str
    message: str
    advice: str
    # The values left to complete, for the short version. `read-profile` lists
    # the points and sentences left out on their own: they are not counted.
    values: int = 0

    def __str__(self) -> str:
        return f"- {self.file} : {self.message}\n  → {self.advice}"


def is_reviewed(text: str) -> bool:
    """`reviewed: true` in the front matter, the block between the `---` lines."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return False
    for line in lines[1:]:
        if line.strip() == "---":
            return False
        key, _, value = line.partition(":")
        if key.strip() == "reviewed":
            return value.strip().lower() == "true"
    return False


def placeholder_lines(text: str, placeholder: str) -> list[int]:
    """The numbers of the lines holding `placeholder`, out of the "About" text."""
    return [
        number
        for number, line in enumerate(text.splitlines(), start=1)
        if has_placeholder(line, [placeholder]) and not line.lstrip().startswith(">")
    ]


def lines_label(lines: list[int]) -> str:
    """`[3, 8]` gives `"lignes 3, 8"`; more than 5 lines end with `…`."""
    shown = ", ".join(str(number) for number in lines[:MAX_LINES_SHOWN])
    if len(lines) > MAX_LINES_SHOWN:
        shown += ", …"
    return f"ligne {shown}" if len(lines) == 1 else f"lignes {shown}"


def empty_portrait_line(text: str) -> int | None:
    """The line of the style portrait when it is still `[INCOMPLETE]`."""
    lines = text.splitlines()
    for number, line in enumerate(lines, start=1):
        title = PORTRAIT_TITLE.match(line)
        if not title or not label_key(title["label"], ["style_portrait"]):
            continue
        for offset, following in enumerate(lines[number:], start=number + 1):
            if following.strip():
                return offset if is_marked(following, TO_COMPLETE) else None
    return None


def file_gaps(path: Path, name: str) -> list[Gap]:
    """Every gap of one profile file, shown to the user as `name`."""
    if not path.exists():
        return [Gap(name, MISSING_FILE, ADVICE_MISSING_FILE)]
    # Some editors on Windows add an invisible mark (BOM) at the start.
    text = path.read_text(encoding="utf-8-sig")
    gaps = []
    if not is_reviewed(text):
        gaps.append(Gap(name, NOT_REVIEWED, ADVICE_NOT_REVIEWED))
    portrait = empty_portrait_line(text)
    for placeholder, advice in (
        (TO_COMPLETE, ADVICE_TO_COMPLETE),
        (MISSING_FIGURE, ADVICE_FIGURE),
    ):
        lines = [n for n in placeholder_lines(text, placeholder) if n != portrait]
        if lines:
            message = f"{len(lines)} {placeholder} ({lines_label(lines)})"
            listed = placeholder == MISSING_FIGURE and path.name != PROFIL_PATH.name
            gaps.append(Gap(name, message, advice, 0 if listed else len(lines)))
    if portrait is not None:
        message = f"portrait de style vide ({lines_label([portrait])})"
        gaps.append(Gap(name, message, ADVICE_PORTRAIT, 1))
    return gaps


def find_gaps(root: Path = Path(".")) -> list[Gap]:
    """Every gap of the three profile files, in the folder `root`."""
    return [
        gap for path in PROFILE_FILES for gap in file_gaps(root / path, path.as_posix())
    ]


def short_message(gaps: list[Gap]) -> str | None:
    """The gaps in one line, for the start of an application, or None."""
    unreviewed = [Path(gap.file).name for gap in gaps if gap.message == NOT_REVIEWED]
    values = sum(gap.values for gap in gaps)
    parts = []
    if unreviewed:
        parts.append(f"Profil pas encore relu : {', '.join(unreviewed)}.")
    if values:
        counted = f"{values} valeur{'s' if values > 1 else ''} à compléter"
        if unreviewed:
            parts.append(f"Il reste aussi {counted}.")
        else:
            parts.append(f"Il reste {counted} dans ton profil.")
    if not parts:
        return None
    return " ".join([*parts, "Tu peux continuer. Détail : `uv run check-ready`."])


def main(argv: list[str] | None = None) -> int:
    """Show the gaps. Always returns 0: a gap never blocks the agent."""
    use_utf8_output()
    parser = argparse.ArgumentParser(
        prog="check-ready",
        description="Liste ce qui manque dans profil.md, experiences.md et "
        "projets.md pour obtenir de meilleurs CV. Ne bloque jamais.",
    )
    parser.parse_args(argv)

    gaps = find_gaps()
    if not gaps:
        print("Profil prêt : rien à signaler.")
        return 0
    if any(gap.message == MISSING_FILE for gap in gaps):
        print("Il manque des fichiers de profil :")
    else:
        print("Ton profil fonctionne déjà. Tes CV seront meilleurs si tu corriges :")
    print("\n".join(str(gap) for gap in gaps))
    return 0


if __name__ == "__main__":
    sys.exit(main())
