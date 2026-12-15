"""Read the page of a job offer from its link: `uv run fetch-offer` (issue #29).

Used by `/candidature` when the user gives a link without the text. Python
downloads the page, so the text is the real one: an AI that reads a web page
may reword it, and the quotes of the analysis could not be checked.

The link is read in `user_data/work/offer_url.txt`, never on the command
line, where a sign of the link could be run by the shell. The text goes to
`user_data/work/offer.txt`:

- many job sites describe the offer in a hidden block made for search
  engines (`JobPosting`, schema.org). It holds this offer only, so it is
  used first;
- otherwise, the visible text of the whole page is kept, and the skill
  leaves out what does not belong to the offer.

Only one page is read, at the request of the user. LinkedIn and Indeed are
never read: their terms of use forbid it. These pages, the ones that need a
browser and the ones that refuse the download end with the same advice:
paste the text.

Messages are in French for now. English texts are tracked in #55.
"""

import argparse
import html
import http.client
import json
import re
import sys
import urllib.request
from html.parser import HTMLParser
from typing import Any
from urllib.parse import quote, urlsplit

from job_application_agent.console import use_utf8_output
from job_application_agent.paths import OFFER_PATH, OFFER_URL_PATH

FORBIDDEN_SITES = ("linkedin.com", "indeed.com", "indeed.fr")
USER_AGENT = "job-application-agent (one page read at the request of its user)"
TIMEOUT_SECONDS = 20
MAX_BYTES = 5_000_000
# Below, the page only holds menus or an error message.
MIN_CHARACTERS = 600

ADVICE = "Colle le texte de l'offre à la place (Ctrl+A, Ctrl+C sur la page)."

SKIPPED_TAGS = {"script", "style", "noscript", "template", "svg", "nav", "footer"}
BLOCK_TAGS = {
    "address", "article", "aside", "blockquote", "br", "dd", "div", "dl", "dt",
    "h1", "h2", "h3", "h4", "h5", "h6", "header", "hr", "li", "main", "ol", "p",
    "section", "table", "td", "th", "title", "tr", "ul",
}  # fmt: skip


class PageError(Exception):
    """A page that cannot be used, shown to the user with what to do."""


# --- HTML to text -------------------------------------------------------------


class TextReader(HTMLParser):
    """Collects the visible text, and the `JobPosting` blocks of a page."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.data_blocks: list[str] = []
        self.skipped: list[str] = []
        self.in_data = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "script" and dict(attrs).get("type") == "application/ld+json":
            self.in_data = True
            self.data_blocks.append("")
        if tag in SKIPPED_TAGS:
            self.skipped.append(tag)
        elif tag in BLOCK_TAGS:
            self.parts.append("\n- " if tag == "li" else "\n")

    def handle_endtag(self, tag: str) -> None:
        if tag == "script":
            self.in_data = False
        if tag in self.skipped:
            while self.skipped.pop() != tag:
                pass
        elif tag in BLOCK_TAGS:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self.in_data:
            self.data_blocks[-1] += data
        elif not self.skipped:
            self.parts.append(data.replace("\n", " "))


def tidy(text: str) -> str:
    """One line per block, with no empty list item and no double blank line."""
    lines = [" ".join(line.split()) for line in text.split("\n")]
    kept: list[str] = []
    item = False
    for line in lines:
        if line == "-":
            # `<li><p>text</p></li>`: the text comes on the next line.
            item = True
        elif line:
            kept.append(f"- {line}" if item else line)
            item = False
    return "\n".join(kept)


def read_html(text: str) -> TextReader:
    reader = TextReader()
    reader.feed(text)
    reader.close()
    return reader


def html_to_text(text: str) -> str:
    return tidy("".join(read_html(text).parts))


# --- The JobPosting block -----------------------------------------------------


def objects_of(data: Any) -> list[dict[str, Any]]:
    """Every object of a data block, which may be a list or a `@graph`."""
    if isinstance(data, list):
        return [item for part in data for item in objects_of(part)]
    if not isinstance(data, dict):
        return []
    return [data, *objects_of(data.get("@graph"))]


def job_postings(blocks: list[str]) -> list[dict[str, Any]]:
    found = []
    for block in blocks:
        try:
            data = json.loads(block, strict=False)
        except json.JSONDecodeError:
            continue
        for item in objects_of(data):
            kind = item.get("@type")
            kinds = kind if isinstance(kind, list) else [kind]
            if "JobPosting" in kinds and isinstance(item.get("description"), str):
                found.append(item)
    return found


def texts_of(value: Any) -> list[str]:
    """The texts of a value, without the type names (`Place`, `Country`)."""
    if isinstance(value, str):
        return [value.strip()] if value.strip() else []
    if isinstance(value, list):
        return [text for item in value for text in texts_of(item)]
    if isinstance(value, dict):
        return [
            text
            for key, item in value.items()
            if not key.startswith("@")
            for text in texts_of(item)
        ]
    return []


def place_of(posting: dict[str, Any]) -> str:
    """The address of the position, each part once."""
    places = posting.get("jobLocation")
    addresses = [
        place.get("address")
        for place in (places if isinstance(places, list) else [places])
        if isinstance(place, dict)
    ]
    return ", ".join(dict.fromkeys(texts_of(addresses)))


def posting_text(posting: dict[str, Any]) -> str:
    """The offer as a text: its header, then its description."""
    company = posting.get("hiringOrganization")
    name = company.get("name") if isinstance(company, dict) else company
    remote = posting.get("jobLocationType") == "TELECOMMUTE"
    header = [
        *texts_of(posting.get("title")),
        *texts_of(name)[:1],
        place_of(posting),
        ", ".join(texts_of(posting.get("employmentType"))),
        "Télétravail complet" if remote else "",
    ]
    description = posting["description"]
    if "<" not in description:
        # Many sites write the tags as `&lt;p&gt;`.
        description = html.unescape(description)
    lines = [html.unescape(line) for line in header if line]
    return "\n".join(lines) + "\n\n" + html_to_text(description)


# --- The page -----------------------------------------------------------------


def check_url(url: str) -> str:
    """The link, ready to be opened."""
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    if parts.scheme not in ("http", "https") or not host:
        raise PageError(f"Ce n'est pas un lien valide : {url}")
    for site in FORBIDDEN_SITES:
        if host == site or host.endswith(f".{site}"):
            raise PageError(f"{site} interdit la lecture automatique. {ADVICE}")
    return quote(url, safe="%/:=&?~#+!$,;'@()*[]")


def download(url: str) -> str:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            content = response.read(MAX_BYTES)
            kind = response.headers.get_content_type()
            charset = response.headers.get_content_charset()
    except (OSError, http.client.HTTPException, ValueError) as error:
        raise PageError(f"La page n'a pas pu être lue ({error}). {ADVICE}") from None
    if kind not in ("text/html", "application/xhtml+xml"):
        raise PageError(f"Ce lien n'est pas une page web ({kind}). {ADVICE}")
    if charset is None:
        declared = re.search(rb"charset=[\"']?([\w-]+)", content[:2048])
        charset = declared[1].decode("ascii") if declared else "utf-8"
    try:
        return content.decode(charset, errors="replace")
    except LookupError:
        return content.decode("utf-8", errors="replace")


def offer_text(page: str) -> tuple[str, bool]:
    """The text of the offer, and whether it is alone, without its page."""
    reader = read_html(page)
    postings = job_postings(reader.data_blocks)
    if len(postings) == 1:
        text = posting_text(postings[0])
        if len(text) >= MIN_CHARACTERS:
            return text, True
    text = tidy("".join(reader.parts))
    if len(text) < MIN_CHARACTERS:
        raise PageError(
            f"La page ne contient pas le texte de l'offre sans navigateur. {ADVICE}"
        )
    return text, False


def main(argv: list[str] | None = None) -> int:
    """Run the command and return its exit code (0 on success, 1 on error)."""
    use_utf8_output()
    parser = argparse.ArgumentParser(
        prog="fetch-offer",
        description=f"Lit la page du lien écrit dans {OFFER_URL_PATH.as_posix()}.",
    )
    parser.parse_args(argv)
    # The text of another offer must never be used if this one fails.
    OFFER_PATH.unlink(missing_ok=True)
    try:
        if not OFFER_URL_PATH.is_file():
            raise PageError(f"Fichier introuvable : {OFFER_URL_PATH.as_posix()}")
        url = OFFER_URL_PATH.read_text(encoding="utf-8-sig").strip()
        text, alone = offer_text(download(check_url(url)))
    except PageError as error:
        print(error, file=sys.stderr)
        return 1
    OFFER_PATH.write_text(text + "\n", encoding="utf-8")
    found = "Offre lue, seule" if alone else "Page entière lue, à trier"
    print(f"{found} : {len(text)} caractères dans {OFFER_PATH.as_posix()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
