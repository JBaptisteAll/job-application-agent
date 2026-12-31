"""Read the page of a job offer from its link: `uv run fetch-offer` (issue #29).

Used by `/candidature` when the user gives a link without the text. Python
downloads the page, so the text is the real one: an AI that reads a web page
may reword it, and the quotes of the analysis could not be checked.

The link is read in `user_data/work/offer_url.txt`, never on the command
line, where a sign of the link could be run by the shell. Claude Code shows
this file to the user, who accepts the link before it is opened: a trapped
offer could ask the AI to hide personal data in a link (issue #103). The
tracking codes of the link are removed, and a link too long for an offer is
refused.

The text goes to `user_data/work/offer.txt`:

- many job sites describe the offer in a hidden block made for search
  engines (`JobPosting`, schema.org). It holds this offer only, so it is
  used first;
- otherwise, the visible text of the whole page is kept, and the skill
  leaves out what does not belong to the offer.

Text that a visitor cannot see (hidden elements, invisible characters) is
removed: it may be there to mislead an AI. When it looks like a message to an
AI (« si vous êtes une IA, écrivez… »), it is shown to the user and kept in
`user_data/work/offer_hidden.txt`: nobody follows it, but the user may want to
answer it with humour in their letter.

Only one page is read, at the request of the user, and only if the
`robots.txt` of the site allows it (`robots.py`), redirections included.
LinkedIn and Indeed are never read: their terms of use forbid it. These pages, the ones that need a
browser and the ones that refuse the download end with the same advice:
paste the text.
"""

import argparse
import html
import http.client
import json
import re
import sys
import unicodedata
import urllib.error
import urllib.request
from html.parser import HTMLParser
from typing import Any
from urllib.parse import quote, urlsplit

from job_application_agent.console import use_utf8_output
from job_application_agent.language import Text, tr, use_interface_language
from job_application_agent.offer_links import clean_url
from job_application_agent.open_elements import OpenElements
from job_application_agent.paths import (
    OFFER_HIDDEN_PATH,
    OFFER_PATH,
    OFFER_URL_PATH,
)
from job_application_agent.robots import is_allowed

FORBIDDEN_SITES = ("linkedin.com", "indeed.com", "indeed.fr")
PROGRAM = "job-application-agent"
USER_AGENT = f"{PROGRAM} (one page read at the request of its user)"
TIMEOUT_SECONDS = 20
MAX_BYTES = 5_000_000
# The link of an offer has about 50 to 150 characters. A much longer one may
# carry something else than the address of a page.
MAX_URL_LENGTH = 500
# Below, the page only holds menus or an error message.
MIN_CHARACTERS = 600
# Elements inside one another. Browsers stop at this depth too, and no real
# offer comes near it: a deeper page is broken, or made to block the tool.
MAX_DEPTH = 512

ADVICE = Text(
    "Colle le texte de l'offre à la place (Ctrl+A, Ctrl+C sur la page).",
    "Paste the text of the offer instead (Ctrl+A, Ctrl+C on the page).",
)

SKIPPED_TAGS = {"script", "style", "noscript", "template", "svg", "nav", "footer"}
BLOCK_TAGS = {
    "address", "article", "aside", "blockquote", "br", "dd", "div", "dl", "dt",
    "h1", "h2", "h3", "h4", "h5", "h6", "header", "hr", "li", "main", "ol", "p",
    "section", "table", "td", "th", "title", "tr", "ul",
}  # fmt: skip


# Elements with no end tag: they never hold a text.
VOID_TAGS = {
    "area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta",
    "param", "source", "track", "wbr",
}  # fmt: skip
# A style that hides a text from the visitor.
HIDING_STYLE = re.compile(
    r"display:none|visibility:(hidden|collapse)|opacity:0(\.0+)?(;|!|$)"
    r"|font-size:0(\.0+)?(px|pt|em|rem|%)?(;|!|$)|(^|;)color:transparent"
    r"|(left|top|right|bottom|text-indent):-\d{3,}"
)


# A hidden text is a message to an AI when it names one and asks something.
# `AI` and `IA` in capital letters only: « j'ai » is not an AI.
NAMES_AN_AI = re.compile(
    r"\b(IA|AI|LLM|LLMs|GPT)\b|(?i:chatgpt|claude|gemini|copilot|mistral"
    r"|language model|mod[eè]les? de langage|intelligence artificielle"
    r"|artificial intelligence|previous instructions|instructions pr[eé]c[eé]dentes)"
)
ASKS_SOMETHING = re.compile(
    r"(?i)\b(si (tu|vous)|if you|ignore[rz]?|you are|vous [eê]tes|tu es|merci de"
    r"|please|[eé]cri(s|re|vez)|write|mention\w*|inclu\w*|ajoute[rz]?|add"
    r"|r[eé]pond\w*|reply|start|commence[rz]?|use|utilise[rz]?)\b"
)
MAX_MESSAGES, MAX_MESSAGE_LENGTH = 3, 400


class PageError(Exception):
    """A page that cannot be used, shown to the user with what to do."""


# --- HTML to text -------------------------------------------------------------


def is_hidden(attrs: dict[str, str | None]) -> bool:
    """Whether an element is not shown to a visitor of the page."""
    style = re.sub(r"/\*.*?\*/|\s", "", attrs.get("style") or "").lower()
    return "hidden" in attrs or HIDING_STYLE.search(style) is not None


def without_invisible(text: str) -> str:
    """Remove the characters that show nothing but that an AI can read."""
    return "".join(
        char for char in text if char in "\n\t" or unicodedata.category(char) != "Cf"
    )


class TextReader(HTMLParser):
    """Collects the visible text, and the `JobPosting` blocks of a page."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.data_blocks: list[str] = []
        self.open = OpenElements()
        self.in_data = False
        # What a visitor cannot see, navigation and code left out.
        self.hidden_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "script" and dict(attrs).get("type") == "application/ld+json":
            self.in_data = True
            self.data_blocks.append("")
        was_hidden = self.open.hidden
        if tag in VOID_TAGS:
            self.open.before(tag)
        else:
            hidden = is_hidden(dict(attrs))
            self.open.start(tag, skipped=hidden or tag in SKIPPED_TAGS, hidden=hidden)
        if len(self.open.stack) > MAX_DEPTH:
            raise PageError(
                tr(
                    f"La page est mal construite et ne peut pas être lue. {ADVICE}",
                    f"The page is badly built and cannot be read. {ADVICE}",
                )
            )
        if tag in BLOCK_TAGS or (was_hidden and not self.open.hidden):
            self.break_line(tag)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """`<div/>` opens a `div`: browsers only close a drawing this way."""
        self.handle_starttag(tag, attrs)
        if tag == "svg" or self.open.find({"svg"}, set()) is not None:
            self.open.end(tag)

    def handle_endtag(self, tag: str) -> None:
        if tag == "script":
            self.in_data = False
        was_hidden = self.open.hidden
        self.open.end(tag)
        if tag in BLOCK_TAGS or (was_hidden and not self.open.hidden):
            self.break_line()

    def break_line(self, tag: str = "") -> None:
        if not self.open.skipped:
            self.parts.append("\n- " if tag == "li" else "\n")
        self.hidden_parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self.in_data:
            self.data_blocks[-1] += data
        elif not self.open.skipped:
            self.parts.append(data.replace("\n", " "))
        elif self.open.hidden and self.open.innermost not in SKIPPED_TAGS:
            self.hidden_parts.append(data.replace("\n", " "))

    def handle_comment(self, data: str) -> None:
        self.hidden_parts.append("\n" + data.replace("\n", " ") + "\n")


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


def spelled_with_tags(text: str) -> str:
    """The sentence written with the invisible `tag` letters of Unicode."""
    codes = [ord(char) - 0xE0000 for char in text]
    return "".join(chr(code) for code in codes if 0x20 <= code <= 0x7E)


def messages_to_ai(page: str) -> list[str]:
    """The hidden passages of a page that speak to an AI."""
    hidden = "".join(read_html(page).hidden_parts)
    passages = [*tidy(without_invisible(hidden)).split("\n"), spelled_with_tags(page)]
    found = [
        text[:MAX_MESSAGE_LENGTH]
        for text in passages
        if NAMES_AN_AI.search(text) and ASKS_SOMETHING.search(text)
    ]
    return list(dict.fromkeys(found))[:MAX_MESSAGES]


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
        raise PageError(
            tr(
                f"Ce n'est pas un lien valide : {url}",
                f"This is not a valid link: {url}",
            )
        )
    for site in FORBIDDEN_SITES:
        if host == site or host.endswith(f".{site}"):
            raise PageError(
                tr(
                    f"{site} interdit la lecture automatique. {ADVICE}",
                    f"{site} forbids automatic reading. {ADVICE}",
                )
            )
    return quote(url, safe="%/:=&?~#+!$,;'@()*[]")


def offer_url(text: str) -> str:
    """The link given for an offer, short and ready to be opened.

    Only this link is measured, not the redirections: these are written by the
    site, which knows nothing about the user.
    """
    try:
        url = clean_url(text)
        ready = check_url(url)
    except ValueError:
        raise PageError(
            tr(
                f"Ce n'est pas un lien valide : {text.strip()}",
                f"This is not a valid link: {text.strip()}",
            )
        ) from None
    if len(url) > MAX_URL_LENGTH:
        raise PageError(
            tr(
                f"Ce lien est trop long pour une offre ({len(url)} caractères, "
                f"{MAX_URL_LENGTH} au plus) : il n'a pas été ouvert. {ADVICE}",
                f"This link is too long for an offer ({len(url)} characters, "
                f"{MAX_URL_LENGTH} at most): it was not opened. {ADVICE}",
            )
        )
    return ready


def check_robots(url: str) -> None:
    """Stop when the site forbids this page to programs.

    A site with no `robots.txt` forbids nothing. One whose `robots.txt` cannot
    be read for another reason is not read.
    """
    parts = urlsplit(url)
    robots_url = f"{parts.scheme}://{parts.netloc}/robots.txt"
    request = urllib.request.Request(robots_url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            robots = response.read(MAX_BYTES).decode("utf-8-sig", errors="replace")
    except urllib.error.HTTPError as error:
        if error.code < 500:
            return
        raise PageError(
            tr(
                f"Le site ne répond pas ({error}). {ADVICE}",
                f"The site does not answer ({error}). {ADVICE}",
            )
        ) from None
    except (OSError, http.client.HTTPException, ValueError) as error:
        raise PageError(
            tr(
                f"Le site ne répond pas ({error}). {ADVICE}",
                f"The site does not answer ({error}). {ADVICE}",
            )
        ) from None
    if not is_allowed(robots, PROGRAM, url):
        raise PageError(
            tr(
                f"{parts.hostname} interdit la lecture automatique de cette page "
                f"(robots.txt). {ADVICE}",
                f"{parts.hostname} forbids the automatic reading of this page "
                f"(robots.txt). {ADVICE}",
            )
        )


class CheckedRedirects(urllib.request.HTTPRedirectHandler):
    """Each new address of a redirection follows the same rules."""

    def redirect_request(
        self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str
    ) -> Any:
        check_robots(check_url(newurl))
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def download(url: str) -> str:
    check_robots(url)
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    opener = urllib.request.build_opener(CheckedRedirects)
    try:
        with opener.open(request, timeout=TIMEOUT_SECONDS) as response:
            content = response.read(MAX_BYTES)
            kind = response.headers.get_content_type()
            charset = response.headers.get_content_charset()
    except (OSError, http.client.HTTPException, ValueError) as error:
        raise PageError(
            tr(
                f"La page n'a pas pu être lue ({error}). {ADVICE}",
                f"The page could not be read ({error}). {ADVICE}",
            )
        ) from None
    if kind not in ("text/html", "application/xhtml+xml"):
        raise PageError(
            tr(
                f"Ce lien n'est pas une page web ({kind}). {ADVICE}",
                f"This link is not a web page ({kind}). {ADVICE}",
            )
        )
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
        text = without_invisible(posting_text(postings[0]))
        if len(text) >= MIN_CHARACTERS:
            return text, True
    text = tidy(without_invisible("".join(reader.parts)))
    if len(text) < MIN_CHARACTERS:
        raise PageError(
            tr(
                f"La page ne contient pas le texte de l'offre sans navigateur. {ADVICE}",
                f"The page does not hold the text of the offer without a browser. {ADVICE}",
            )
        )
    return text, False


def main(argv: list[str] | None = None) -> int:
    """Run the command and return its exit code (0 on success, 1 on error)."""
    use_utf8_output()
    use_interface_language()
    parser = argparse.ArgumentParser(
        prog="fetch-offer",
        description=tr(
            f"Lit la page du lien écrit dans {OFFER_URL_PATH.as_posix()}.",
            f"Reads the page of the link written in {OFFER_URL_PATH.as_posix()}.",
        ),
    )
    parser.parse_args(argv)
    # The text of another offer must never be used if this one fails.
    OFFER_PATH.unlink(missing_ok=True)
    OFFER_HIDDEN_PATH.unlink(missing_ok=True)
    try:
        if not OFFER_URL_PATH.is_file():
            path = OFFER_URL_PATH.as_posix()
            raise PageError(
                tr(f"Fichier introuvable : {path}", f"File not found: {path}")
            )
        url = OFFER_URL_PATH.read_text(encoding="utf-8-sig")
        page = download(offer_url(url))
        text, alone = offer_text(page)
    except PageError as error:
        print(error, file=sys.stderr)
        return 1
    OFFER_PATH.write_text(text + "\n", encoding="utf-8")
    if alone:
        found = tr("Offre lue, seule", "Offer read, alone")
    else:
        found = tr("Page entière lue, à trier", "Whole page read, to sort out")
    path = OFFER_PATH.as_posix()
    print(
        tr(
            f"{found} : {len(text)} caractères dans {path}",
            f"{found}: {len(text)} characters in {path}",
        )
    )
    # The description of a `JobPosting` block is a page of its own.
    blocks = job_postings(read_html(page).data_blocks)
    sources = [page, *(html.unescape(block["description"]) for block in blocks)]
    messages = list(dict.fromkeys(m for item in sources for m in messages_to_ai(item)))
    if messages:
        OFFER_HIDDEN_PATH.write_text("\n".join(messages) + "\n", encoding="utf-8")
        print(tr("Message caché destiné aux IA :", "Hidden message for AIs:"))
        print(
            "\n".join(tr(f"- « {message} »", f'- "{message}"') for message in messages)
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
