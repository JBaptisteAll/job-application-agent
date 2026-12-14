"""List what the profile files still miss: `uv run check-ready` (issue #25).

Before a CV is generated (milestone 5), the agent reads `profil.md`,
`experiences.md` and `projets.md` and lists what would make the CV better:

- a file that does not exist yet;
- a file not reviewed yet (`reviewed: false` at the top);
- a `[À COMPLÉTER]` left: the value is not shown on the CV;
- a `[CHIFFRE ?]` left: the bullet point is left out of the CV;
- a style portrait left empty in section 12 of `profil.md` (issue #76):
  cover letters then use a neutral professional style.

This check **never blocks**. A user trying the tool for the first time must
get a CV without spending hours on the files first: each gap comes with an
advice that says what the user gains by fixing it, and the line where to
look. A placeholder never ends up in a CV: the generation leaves the value
or the point out.

The "About this file" text at the top of each file mentions the
placeholders to explain them: lines starting with `>` are skipped.

Messages are in French for now. English texts are tracked in #55.
"""

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path

from job_application_agent.console import use_utf8_output
from job_application_agent.profile_writer import LABELS_FR, TO_COMPLETE
from job_application_agent.write_profile import MISSING_FIGURE, OUTPUTS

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
    "à la place du [À COMPLÉTER]."
)

MISSING_FILE = "fichier absent"
PORTRAIT_TITLE = f"### {LABELS_FR['style_portrait']} "

# Line numbers shown for one placeholder, so the message stays short.
MAX_LINES_SHOWN = 5


@dataclass(frozen=True)
class Gap:
    """Something missing in a profile file, with what to do about it."""

    file: str
    message: str
    advice: str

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
        if placeholder in line and not line.lstrip().startswith(">")
    ]


def lines_label(lines: list[int]) -> str:
    """`[3, 8]` gives `"lignes 3, 8"`; more than 5 lines end with `…`."""
    shown = ", ".join(str(number) for number in lines[:MAX_LINES_SHOWN])
    if len(lines) > MAX_LINES_SHOWN:
        shown += ", …"
    return f"ligne {shown}" if len(lines) == 1 else f"lignes {shown}"


def empty_portrait_line(text: str) -> int | None:
    """The line of the style portrait when it is still `[À COMPLÉTER]`."""
    lines = text.splitlines()
    for number, line in enumerate(lines, start=1):
        if not line.startswith(PORTRAIT_TITLE):
            continue
        for offset, following in enumerate(lines[number:], start=number + 1):
            if following.strip():
                return offset if following.strip() == TO_COMPLETE else None
    return None


def file_gaps(path: Path, name: str) -> list[Gap]:
    """Every gap of one profile file, shown to the user as `name`."""
    if not path.exists():
        return [Gap(name, MISSING_FILE, ADVICE_MISSING_FILE)]
    text = path.read_text(encoding="utf-8")
    gaps = []
    if not is_reviewed(text):
        gaps.append(Gap(name, "pas encore relu", ADVICE_NOT_REVIEWED))
    portrait = empty_portrait_line(text)
    for placeholder, advice in (
        (TO_COMPLETE, ADVICE_TO_COMPLETE),
        (MISSING_FIGURE, ADVICE_FIGURE),
    ):
        lines = [n for n in placeholder_lines(text, placeholder) if n != portrait]
        if lines:
            message = f"{len(lines)} {placeholder} ({lines_label(lines)})"
            gaps.append(Gap(name, message, advice))
    if portrait is not None:
        message = f"portrait de style vide ({lines_label([portrait])})"
        gaps.append(Gap(name, message, ADVICE_PORTRAIT))
    return gaps


def find_gaps(root: Path = Path(".")) -> list[Gap]:
    """Every gap of the three profile files, in the folder `root`."""
    return [
        gap for path in PROFILE_FILES for gap in file_gaps(root / path, path.as_posix())
    ]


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
