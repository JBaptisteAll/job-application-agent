"""Prepare the sources of the writing style portrait, without any AI call (#76).

The portrait of section 12 of `profil.md` is written by the AI from texts the
user wrote: LinkedIn posts, former cover letters, or both (question 11 of the
onboarding). This module selects and cleans those texts by code, so that the
AI only reads what it needs:

- posts: the 10 most recent posts with text of their own. A repost with no
  text is left out. Emojis, links and hashtags are removed first.
- letters: the 5 most recent former cover letters (PDF or DOCX) of
  `user_data/cover_letters/`, from the line after the salutation (or after
  the subject line) to the end. Only the body is useful for the style.

`uv run style-sources` reads the answer to question 11, then writes the
selected texts in `user_data/work/style_sources.json`, the only file the AI
reads to write the portrait. It never blocks: a missing source is reported,
and the profile works without a portrait.

The rules come from the "Writing style" section of `docs/onboarding.md`.
"""

import argparse
import json
import re
import sys
import zipfile
from pathlib import Path
from typing import Any

import docx
from docx.opc.exceptions import PackageNotFoundError
from pypdf import PdfReader
from pypdf.errors import PdfReadError

from job_application_agent.archive import read_archive
from job_application_agent.cleaning import clean_post, clean_text, parse_date
from job_application_agent.console import use_utf8_output
from job_application_agent.init_profile import (
    InitError,
    check_archive,
    find_latest_archive,
    write_json,
)
from job_application_agent.language import Text, tr, use_interface_language
from job_application_agent.onboarding_answers import NO_STYLE
from job_application_agent.paths import (
    ANSWERS_PATH,
    ARCHIVE_FOLDER,
    COVER_LETTERS_FOLDER,
    STYLE_SOURCES_PATH,
)

# Why a letter is left out.
NOT_READ = Text("format non lu (PDF ou DOCX)", "format not read (PDF or DOCX only)")
UNREADABLE = Text("fichier illisible", "unreadable file")
NO_TEXT = Text("aucun texte (PDF scanné ?)", "no text (scanned PDF?)")

USES_POSTS = {"posts", "les deux"}
USES_LETTERS = {"lettres", "les deux"}

MAX_POSTS = 10
MAX_LETTERS = 5
LETTER_SUFFIXES = {".pdf", ".docx"}

# Where the body of a letter starts. A salutation is a short line that starts
# with one of these words. Without a salutation, the body starts after the
# subject line. Without both, the whole letter is kept.
_SALUTATION = re.compile(
    r"^(madame|monsieur|mesdames|messieurs|bonjour|chère|cher|dear|hello|hi|"
    r"to whom)\b",
    re.IGNORECASE,
)
_SUBJECT = re.compile(r"^(objet|subject|re)\s*:", re.IGNORECASE)
_SALUTATION_MAX_LENGTH = 80

# Emojis and the invisible characters that build them (variation selector,
# zero width joiner, keycap). Arrows and usual symbols such as "→" or "©" are
# kept: they belong to the text.
_EMOJI = re.compile(
    "["
    "\U0001f000-\U0001faff"  # pictographs, faces, flags, skin tones
    "☀-➿"  # misc symbols and dingbats (☀, ✅, ✨)
    "⬀-⯿"  # stars and squares (⭐, ⬛)
    "️‍⃣"
    "]"
)
_LINK = re.compile(r"(?:https?://|www\.)\S+", re.IGNORECASE)
_HASHTAG = re.compile(r"#(\w+)")
# A line made only of hashtags, spaces and separators: the block at the end
# of a post.
_HASHTAG_LINE = re.compile(r"^(?:[\s,;.|·-]*#\w+)+[\s,;.|·-]*$")
_SPACES = re.compile(r"[ \t]+")
_BLANK_LINES = re.compile(r"\n{3,}")


def remove_emojis_links_hashtags(text: str) -> str:
    """Remove what must never reach the AI: emojis, links and hashtags.

    A line made only of hashtags is removed. Inside a sentence, only the `#`
    is removed, so the sentence stays whole:
    `"J'ai appris #Python"` gives `"J'ai appris Python"`.
    """
    text = _EMOJI.sub("", text)
    text = _LINK.sub("", text)
    lines = [line for line in text.splitlines() if not _HASHTAG_LINE.match(line)]
    text = "\n".join(lines)
    text = _HASHTAG.sub(r"\1", text)
    lines = [_SPACES.sub(" ", line).strip() for line in text.splitlines()]
    return _BLANK_LINES.sub("\n\n", "\n".join(lines)).strip()


def select_posts(
    shares: list[dict[str, str]], limit: int = MAX_POSTS
) -> list[dict[str, Any]]:
    """Return the `limit` most recent posts that have text of their own.

    `shares` are the rows of `Shares.csv` read by `read_archive`. A post with
    no text left after cleaning (a repost, or only emojis and hashtags) is
    left out. Each post is `{"date": "YYYY-MM-DD", "text": ...}`.
    """
    posts = []
    for row in shares:
        text = remove_emojis_links_hashtags(clean_post(row.get("ShareCommentary", "")))
        if text:
            posts.append({"date": parse_date(row.get("Date", "")) or "", "text": text})
    posts.sort(key=lambda post: post["date"], reverse=True)
    return posts[:limit]


def letter_body(text: str) -> tuple[str, str]:
    """Return the body of a letter and where it starts.

    The body starts on the line after the first salutation (`"salutation"`),
    or else after the first subject line (`"subject"`), and runs to the end.
    Without both, the whole text is returned (`"none"`).
    """
    lines = text.splitlines()
    for start, pattern in (("salutation", _SALUTATION), ("subject", _SUBJECT)):
        for index, line in enumerate(lines):
            line = line.strip()
            if len(line) <= _SALUTATION_MAX_LENGTH and pattern.match(line):
                return "\n".join(lines[index + 1 :]).strip(), start
    return text.strip(), "none"


def read_letter_text(path: Path) -> str:
    """Return the raw text of a PDF or DOCX letter."""
    if path.suffix.lower() == ".pdf":
        reader = PdfReader(path)
        return "\n".join(page.extract_text() or "" for page in reader.pages)
    document = docx.Document(str(path))
    return "\n".join(paragraph.text for paragraph in document.paragraphs)


def select_letters(
    folder: Path, limit: int = MAX_LETTERS
) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    """Read the `limit` most recent letters of `folder`.

    Returns the letters kept, each `{"file", "start", "text"}`, and the files
    left out, each `{"file", "reason"}`: a format that cannot be read, a file
    that cannot be opened, or a PDF with no text (a scan). `README.md` is the
    folder's own file and is never listed. A missing folder gives nothing.
    """
    if not folder.is_dir():
        return [], []
    letters: list[dict[str, Any]] = []
    skipped: list[dict[str, str]] = []
    candidates = []
    for path in sorted(folder.iterdir()):
        if not path.is_file() or path.name.lower() == "readme.md":
            continue
        if path.suffix.lower() in LETTER_SUFFIXES:
            candidates.append(path)
        else:
            skipped.append({"file": path.name, "reason": str(NOT_READ)})
    candidates.sort(key=lambda path: path.stat().st_mtime, reverse=True)
    for path in candidates:
        if len(letters) == limit:
            break
        try:
            raw = read_letter_text(path)
        except (
            PdfReadError,
            PackageNotFoundError,
            zipfile.BadZipFile,
            ValueError,
            KeyError,
            OSError,
        ):
            skipped.append({"file": path.name, "reason": str(UNREADABLE)})
            continue
        body, start = letter_body(remove_emojis_links_hashtags(clean_text(raw)))
        if not body:
            skipped.append({"file": path.name, "reason": str(NO_TEXT)})
            continue
        letters.append({"file": path.name, "start": start, "text": body})
    return letters, skipped


def read_posts(archive: Path | None) -> tuple[list[dict[str, Any]], str | None]:
    """Return the selected posts of the archive, or a message if it fails."""
    try:
        zip_path = archive or find_latest_archive(ARCHIVE_FOLDER)
        check_archive(zip_path)
    except InitError as error:
        return [], str(error)
    return select_posts(read_archive(zip_path)["Shares"]), None


def build_sources(
    answer: str,
    archive: Path | None = None,
    letters_folder: Path = COVER_LETTERS_FOLDER,
) -> tuple[dict[str, Any], list[str]]:
    """Select the sources asked at question 11.

    Returns the content of `style_sources.json` and the messages to show.
    `ready` is false when no source can be used: the AI then writes no
    portrait.
    """
    posts: list[dict[str, Any]] = []
    letters: list[dict[str, Any]] = []
    skipped: list[dict[str, str]] = []
    messages: list[str] = []

    if answer in USES_POSTS:
        posts, error = read_posts(archive)
        if error:
            messages.append(tr(f"Posts non lus : {error}", f"Posts not read: {error}"))
        elif not posts:
            messages.append(
                tr(
                    "Aucun post avec ton propre texte dans l'archive.",
                    "No post with your own text in the archive.",
                )
            )
    if answer in USES_LETTERS:
        letters, skipped = select_letters(letters_folder)
        if not letters:
            messages.append(
                tr(
                    f"Aucune lettre lue dans {letters_folder.as_posix()}/ : dépose-y "
                    "tes anciennes lettres (PDF ou DOCX).",
                    f"No letter read in {letters_folder.as_posix()}/: put your "
                    "former letters there (PDF or DOCX).",
                )
            )
        messages.extend(
            tr(
                f"Lettre ignorée : {item['file']} ({item['reason']})",
                f"Letter ignored: {item['file']} ({item['reason']})",
            )
            for item in skipped
        )
        messages.extend(
            tr(
                f"Corps non détecté, lettre gardée en entier : {letter['file']}",
                f"Body not found, whole letter kept: {letter['file']}",
            )
            for letter in letters
            if letter["start"] == "none"
        )

    data = {
        "style_sources": answer,
        "ready": bool(posts or letters),
        "posts": posts,
        "letters": letters,
    }
    return data, messages


def read_answer(path: Path = ANSWERS_PATH) -> str:
    """Return the answer to question 11, checked by `check-answers`."""
    try:
        answers = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise InitError(
            tr(
                f"Réponses introuvables : {path.as_posix()}. Lance d'abord "
                "/init-profil.",
                f"Answers not found: {path.as_posix()}. Run /init-profil first.",
            )
        ) from None
    except json.JSONDecodeError:
        raise InitError(
            tr(
                f"Réponses illisibles : {path.as_posix()}",
                f"Unreadable answers: {path.as_posix()}",
            )
        ) from None
    return answers.get("style_sources") or NO_STYLE


def main(argv: list[str] | None = None) -> int:
    """Run the command. Returns 1 only when the answers cannot be read."""
    use_utf8_output()
    use_interface_language()
    parser = argparse.ArgumentParser(
        prog="style-sources",
        description=tr(
            "Prépare les posts et les lettres qui servent au portrait de style "
            "(section 12 de profil.md). Ne bloque jamais.",
            "Prepares the posts and the letters used for the style portrait "
            "(section 12 of profil.md). Never blocks.",
        ),
    )
    parser.add_argument(
        "archive",
        nargs="?",
        type=Path,
        help=tr(
            f"chemin du .zip (par défaut : le plus récent de {ARCHIVE_FOLDER}/)",
            f"path of the .zip (default: the most recent of {ARCHIVE_FOLDER}/)",
        ),
    )
    args = parser.parse_args(argv)

    try:
        answer = read_answer()
    except InitError as error:
        print(error, file=sys.stderr)
        return 1

    if answer == NO_STYLE:
        STYLE_SOURCES_PATH.unlink(missing_ok=True)
        print(
            tr(
                "Style d'écriture : aucun portrait demandé (style professionnel "
                "neutre).",
                "Writing style: no portrait asked (neutral professional style).",
            )
        )
        return 0

    data, messages = build_sources(answer, args.archive)
    write_json(data, STYLE_SOURCES_PATH)
    for message in messages:
        print(message)
    if data["ready"]:
        posts, letters = len(data["posts"]), len(data["letters"])
        path = STYLE_SOURCES_PATH.as_posix()
        print(
            tr(
                f"Style d'écriture : {posts} post(s) et {letters} lettre(s) "
                f"retenus. Écrit dans {path}",
                f"Writing style: {posts} post(s) and {letters} letter(s) kept. "
                f"Written in {path}",
            )
        )
    else:
        print(
            tr(
                "Style d'écriture : aucune source utilisable, pas de portrait pour "
                "l'instant. Les lettres suivront un style professionnel neutre.",
                "Writing style: no usable source, so no portrait for now. The "
                "letters will follow a neutral professional style.",
            )
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
