"""Search the data of a real user in the files created for another (issue #33).

The whole flow is tried with Camille Exemple, an invented person, in a fresh
clone. At the end, no file may hold the data of the real user, nor a KUMQUAT
word of the fictional export, which marks what the agent must never take:

    uv run find-personal-data <folder of the repository with the real profile>

The command reads the real profile there, then searches these values in every
file of `user_data/` of the current folder, names of files included. The text of
a Word or PDF file is compressed: a usual search in the files would miss it.

- The real values are **never shown**, only what they are (« email »): the
  output can be shared.
- Case, accents, spaces and hyphens do not count. A phone is found however it is
  written.
- A file that cannot be read is listed: silence never means that it is clean.

With `--repository`, the command searches the files that Git publishes instead
(issue #34), before a release for example:

    uv run find-personal-data --repository

- The files are the ones of Git, with the new ones not committed yet. The files
  that Git ignores, such as `user_data/`, are never published: they are left out.
- The real profile is the one of the current folder, unless a folder is given.
- The name of the author in the license is public on purpose, and the GitHub link
  is the address of the repository: neither is a leak.

Exit code 0 means that nothing was found, 1 that something was found or that
the search is not complete. No AI is called here. A tool to develop
the project, not for its users: its messages stay in French.
"""

import argparse
import html
import re
import subprocess
import sys
import unicodedata
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pypdf import PdfReader
from pypdf.errors import PyPdfError

from job_application_agent.console import use_utf8_output
from job_application_agent.identifiers import main_title
from job_application_agent.paths import ARCHIVE_FOLDER, USER_DATA
from job_application_agent.profile_reader import ReadError
from job_application_agent.read_profile import read_profile

WITNESS = "KUMQUAT"
TEXT_SUFFIXES = {".csv", ".html", ".json", ".md", ".toml", ".txt"}
# The README.md files of the repository, the only ones that no command creates.
REPOSITORY_FILES = {
    USER_DATA / "README.md",
    USER_DATA / "linkedin_export" / "README.md",
    USER_DATA / "cover_letters" / "README.md",
}
# Where the name of the author is public on purpose.
AUTHOR_FILES = {"LICENSE", "pyproject.toml"}
AUTHOR_KINDS = {"prénom", "nom"}
GITHUB_KIND = "lien GitHub"
# The end of a phone that never changes: +33 6..., 0033 6... and 06...
PHONE_DIGITS = 9
# A LinkedIn position can have such a word as its company. It is no one's data,
# and the questions of `/init-profil` hold it for everybody.
NOT_A_COMPANY = {"freelance", "independant", "self employed", "auto entrepreneur"}

_LINE_END = re.compile(r"</w:p>|<w:(?:br|cr|tab)\b[^>]*>")
_TAG = re.compile(r"<[^>]+>")
_SEPARATORS = re.compile(r"[\s_\-‐‑–—]+")
_BETWEEN_DIGITS = re.compile(r"(?<=\d)[\s.\-/()]+(?=\d)")


class SearchError(Exception):
    """An expected problem, shown to the user as a plain message."""


# --- Reading the files ------------------------------------------------------


def word_text(path: Path) -> str:
    """The text of every part of a Word file, with its links and its properties.

    Word can cut a word in several pieces: without the tags, it is whole again.
    """
    texts = []
    with zipfile.ZipFile(path) as archive:
        for name in archive.namelist():
            if name.endswith(".rels"):
                texts.append(archive.read(name).decode("utf-8"))
            elif name.endswith(".xml"):
                xml = archive.read(name).decode("utf-8")
                if name.startswith("word/"):
                    texts.append(_TAG.sub("", _LINE_END.sub("\n", xml)))
                else:
                    texts.append(_TAG.sub("\n", xml))
    return html.unescape("\n".join(texts))


def pdf_text(path: Path) -> str:
    """The text of a PDF file, with its links and its properties."""
    reader = PdfReader(path)
    texts = [str(value) for value in (reader.metadata or {}).values()]
    for page in reader.pages:
        texts.append(page.extract_text())
        for annotation in page.annotations or []:
            action = annotation.get_object().get("/A")
            if action is not None:
                texts.append(str(action.get_object().get("/URI", "")))
    return "\n".join(texts)


def file_text(path: Path, code: bool = False) -> str:
    """The text of a file, or a `SearchError` when it cannot be read.

    With `code`, a file of an unknown type is read as text: the repository holds
    code, settings and files without extension.
    """
    try:
        if path.suffix.lower() == ".docx":
            return word_text(path)
        if path.suffix.lower() == ".pdf":
            return pdf_text(path)
        if code or path.suffix.lower() in TEXT_SUFFIXES:
            return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError, zipfile.BadZipFile, PyPdfError) as error:
        raise SearchError(f"illisible ({type(error).__name__})") from None
    raise SearchError("type de fichier inconnu")


def created_files(root: Path = Path(".")) -> list[Path]:
    """Every file of `user_data/`, out of the export and of the README files."""
    return sorted(
        path
        for path in (root / USER_DATA).rglob("*")
        if path.is_file()
        and path.relative_to(root) not in REPOSITORY_FILES
        and not (
            path.suffix.lower() == ".zip" and (root / ARCHIVE_FOLDER) in path.parents
        )
    )


def repository_files(root: Path = Path(".")) -> list[Path]:
    """Every file that Git publishes, or would publish with the next commit."""
    command = ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"]
    try:
        result = subprocess.run(command, cwd=root, capture_output=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        raise SearchError(
            "Git ne donne pas la liste des fichiers. Lance la commande depuis la "
            "racine du dépôt."
        ) from None
    names = dict.fromkeys(result.stdout.decode("utf-8").split("\0"))
    # A file deleted but not committed yet is still in the list of Git.
    return [root / name for name in names if name and (root / name).is_file()]


# --- Comparing --------------------------------------------------------------


def simplified(text: str) -> str:
    """Without case, accents, line breaks, hyphens and repeated spaces."""
    decomposed = unicodedata.normalize("NFKD", text)
    plain = "".join(sign for sign in decomposed if not unicodedata.combining(sign))
    return _SEPARATORS.sub(" ", plain).casefold().strip()


@dataclass(frozen=True)
class Value:
    """A value to search. `kind` is the only part ever shown."""

    kind: str
    text: str
    phone: bool = False
    # A company can have a very short name: it must not be a part of a word.
    whole_word: bool = False

    def is_in(self, text: str) -> bool:
        if self.phone:
            digits = re.sub(r"\D", "", self.text)[-PHONE_DIGITS:]
            return bool(digits) and digits in _BETWEEN_DIGITS.sub("", text)
        searched = simplified(self.text)
        if self.whole_word:
            pattern = rf"(?<!\w){re.escape(searched)}(?!\w)"
            return re.search(pattern, simplified(text)) is not None
        return searched in simplified(text)


def real_values(profile: dict[str, Any]) -> tuple[list[Value], list[str]]:
    """What to search from a real profile, and the main values it does not hold."""
    identity = profile["identity"]
    values, missing = [], []
    for key, kind in (
        ("first_name", "prénom"),
        ("last_name", "nom"),
        ("email", "email"),
        ("phone", "téléphone"),
    ):
        if text := identity.get(key):
            values.append(Value(kind, text, phone=key == "phone"))
        else:
            missing.append(kind)
    for key, kind in (
        ("linkedin_url", "lien LinkedIn"),
        ("github_url", GITHUB_KIND),
        ("portfolio", "lien du portfolio"),
    ):
        if text := identity.get(key):
            # With or without https:// and the last slash, it is the same link.
            link = re.sub(r"^https?://(www\.)?", "", text).rstrip("/")
            values.append(Value(kind, link))
    named = [("entreprise", item["company"]) for item in profile["experiences"]]
    named += [("école", item["school"]) for item in profile["education"]]
    named += [
        ("projet", main_title(item.get(key)))
        for item in profile["projects"]
        for key in ("name_fr", "name_en")
    ]
    values += [
        Value(kind, name, whole_word=True)
        for kind, name in dict.fromkeys(named)
        if name and simplified(name) not in NOT_A_COMPANY
    ]
    return values, missing


# --- Searching --------------------------------------------------------------


@dataclass
class Result:
    """What the search read and found. It never holds a real value."""

    read: int = 0
    # The file, and the kinds of values found in it.
    found: dict[str, list[str]] = field(default_factory=dict)
    # The file, and why it could not be read.
    unread: dict[str, str] = field(default_factory=dict)


def search(
    values: list[Value], root: Path = Path("."), repository: bool = False
) -> Result:
    """Search every value in the text and the name of each file."""
    result = Result()
    for path in repository_files(root) if repository else created_files(root):
        name = path.relative_to(root).as_posix()
        text = name
        try:
            text += "\n" + file_text(path, code=repository)
            result.read += 1
        except SearchError as error:
            result.unread[name] = str(error)
        public = AUTHOR_KINDS if repository and name in AUTHOR_FILES else set()
        kinds = [
            value.kind
            for value in values
            if value.kind not in public and value.is_in(text)
        ]
        if kinds:
            result.found[name] = list(dict.fromkeys(kinds))
    return result


def render(result: Result, values: list[Value], missing: list[str]) -> str:
    """The report, without any real value."""
    counts: dict[str, int] = {}
    for value in values:
        counts[value.kind] = counts.get(value.kind, 0) + 1
    searched = ", ".join(
        kind if count == 1 else f"{kind} ({count})" for kind, count in counts.items()
    )
    lines = [f"Cherché : {searched}.", f"Fichiers lus : {result.read}."]
    if missing:
        lines.append(f"Absent de ton profil, donc pas cherché : {', '.join(missing)}.")
    if result.unread:
        lines += ["", "Fichiers non lus, à ouvrir toi-même :"]
        lines += [f"- {name} : {reason}" for name, reason in result.unread.items()]
    lines.append("")
    if result.found:
        lines.append("Données trouvées :")
        lines += [f"- {name} : {', '.join(k)}" for name, k in result.found.items()]
    else:
        lines.append("Aucune de ces données n'a été trouvée.")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    """Run the command and return its exit code (0 when nothing was found)."""
    use_utf8_output()
    parser = argparse.ArgumentParser(
        prog="find-personal-data",
        description="Cherche tes vraies données dans les fichiers créés pour le "
        "profil inventé, ou dans les fichiers que Git publie. Tes données ne sont "
        "jamais affichées.",
    )
    parser.add_argument(
        "real",
        type=Path,
        nargs="?",
        help="dossier du dépôt qui contient ton vrai profil",
    )
    parser.add_argument(
        "--repository",
        action="store_true",
        help="cherche dans les fichiers que Git publie, avant une nouvelle version",
    )
    args = parser.parse_args(argv)
    if args.real is None:
        if not args.repository:
            parser.error("donne le dossier de ton vrai profil, ou --repository")
        args.real = Path(".")
    try:
        if not args.repository and args.real.resolve() == Path.cwd():
            raise SearchError(
                "Lance cette commande depuis le dossier de l'essai, et donne-lui le "
                "dossier de ton vrai profil : ici, c'est le même."
            )
        profile, _ = read_profile(args.real)
        if not args.repository and not created_files():
            raise SearchError(
                f"Aucun fichier à lire dans {USER_DATA.as_posix()}/. Lance la commande "
                "depuis la racine du dépôt, après l'essai."
            )
        values, missing = real_values(profile)
        if args.repository:
            # The witness word is written in the fictional export and its tests.
            values = [value for value in values if value.kind != GITHUB_KIND]
        else:
            values.append(Value("mot témoin", WITNESS))
        result = search(values, repository=args.repository)
    except (SearchError, ReadError) as error:
        print(error, file=sys.stderr)
        return 1
    print(render(result, values, missing))
    return 1 if result.found or result.unread or missing else 0


if __name__ == "__main__":
    sys.exit(main())
