"""Tests for `fetch-offer` (issue #29). Every page is fictional and local."""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from job_application_agent.offer_page import (
    PageError,
    check_url,
    html_to_text,
    main,
    offer_text,
)
from job_application_agent.paths import OFFER_PATH, OFFER_URL_PATH, WORK

LONG = "Vous analysez les ventes de nos magasins avec les équipes métier. " * 12
DESCRIPTION = f"<p>{LONG}</p><ul><li>SQL &amp; Python</li><li><p>dbt</p></li></ul>"


def posting(**changes) -> dict:
    return {
        "@context": "https://schema.org",
        "@type": "JobPosting",
        "title": "Data Analyst H/F",
        "hiringOrganization": {"@type": "Organization", "name": "Exemple SA"},
        "jobLocation": {
            "@type": "Place",
            "address": {"@type": "PostalAddress", "addressLocality": "Lyon"},
        },
        "employmentType": "FULL_TIME",
        "description": DESCRIPTION,
    } | changes


def page(*data, body: str = "") -> str:
    blocks = "".join(
        f'<script type="application/ld+json">{json.dumps(item)}</script>'
        for item in data
    )
    return (
        f"<html><head><title>Offre</title>{blocks}<style>p {{}}</style></head><body>"
        f"<nav>Menu</nav>{body}<footer>Mentions légales</footer></body></html>"
    )


# --- Reading a page -----------------------------------------------------------


def test_html_to_text_keeps_one_line_per_block():
    html = (
        "<h1>Data\n  Analyst</h1><p>CDI<br>Lyon</p>"
        "<ul><li>SQL</li><li><p>dbt</p></li><li></li></ul><script>x()</script>"
    )
    assert html_to_text(html) == "Data Analyst\nCDI\nLyon\n- SQL\n- dbt"


def test_the_job_posting_block_is_used_first():
    text, alone = offer_text(page(posting(), body=f"<p>Offres similaires {LONG}</p>"))
    assert alone
    assert text.startswith("Data Analyst H/F\nExemple SA\nLyon\nFULL_TIME\n\nVous")
    assert text.endswith("- SQL & Python\n- dbt")
    assert "similaires" not in text


@pytest.mark.parametrize(
    "data",
    [
        [{"@type": "WebSite"}, posting()],
        {"@graph": [{"@type": "Organization"}, posting()]},
        posting(**{"@type": ["JobPosting", "Thing"]}),
        # Tags written as text.
        posting(description=DESCRIPTION.replace("<", "&lt;").replace(">", "&gt;")),
        posting(hiringOrganization="Exemple SA", jobLocation=None),
    ],
)
def test_the_shapes_of_the_block(data):
    text, alone = offer_text(page(data))
    assert alone
    assert "Exemple SA" in text
    assert "<p>" not in text
    assert "- dbt" in text


def test_a_full_remote_posting():
    text, _ = offer_text(page(posting(jobLocationType="TELECOMMUTE")))
    assert "Télétravail complet" in text


@pytest.mark.parametrize(
    "blocks",
    [(), (posting(), posting(title="Data Engineer")), (posting(description="Voir"),)],
)
def test_without_one_clear_posting_the_whole_page_is_kept(blocks):
    text, alone = offer_text(page(*blocks, body=f"<h1>Data Analyst</h1><p>{LONG}</p>"))
    assert not alone
    assert "Data Analyst\nVous analysez" in text
    assert "Menu" not in text
    assert "Mentions légales" not in text


def test_a_broken_block_is_ignored():
    html = page(body=f"<script type='application/ld+json'>{{oops</script><p>{LONG}</p>")
    assert offer_text(html)[1] is False


def test_a_page_that_needs_a_browser():
    with pytest.raises(PageError, match="sans navigateur.*Colle le texte"):
        offer_text(page(body="<div id='app'>Chargement</div>"))


# --- Links --------------------------------------------------------------------


@pytest.mark.parametrize(
    "url",
    [
        "https://www.linkedin.com/jobs/view/1",
        "https://fr.linkedin.com/jobs/view/1",
        "https://fr.indeed.com/viewjob?jk=1",
        "https://INDEED.fr/emploi",
    ],
)
def test_sites_that_forbid_it_are_never_read(url):
    with pytest.raises(PageError, match="interdit la lecture automatique. Colle"):
        check_url(url)


@pytest.mark.parametrize("url", ["", "offre", "file:///etc/passwd", "ftp://a.com/b"])
def test_what_is_not_a_link(url):
    with pytest.raises(PageError, match="pas un lien valide"):
        check_url(url)


def test_accents_and_spaces_of_a_link_are_encoded():
    assert check_url("https://a.com/été 1?x=%20&y=1") == (
        "https://a.com/%C3%A9t%C3%A9%201?x=%20&y=1"
    )
    assert check_url("https://notlinkedin.com/1") == "https://notlinkedin.com/1"


# --- The command, with a local site -------------------------------------------


class Site(BaseHTTPRequestHandler):
    """`/offre` in an old encoding, `/pdf`, and 403 for the rest."""

    def do_GET(self):
        content, kind = page(posting()).encode(), "text/html; charset=utf-8"
        if self.path == "/ancienne":
            body = f"<meta charset='iso-8859-1'><p>Équipe data. {LONG}</p>"
            content, kind = page(body=body).encode("iso-8859-1"), "text/html"
        elif self.path == "/pdf":
            kind = "application/pdf"
        self.send_response(403 if self.path == "/refus" else 200)
        self.send_header("Content-Type", kind)
        self.end_headers()
        self.wfile.write(content)

    def log_message(self, *args):
        pass


@pytest.fixture
def run(tmp_path, monkeypatch, capsys):
    """Run the command on a page of the local site."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    WORK.mkdir(parents=True)
    OFFER_PATH.write_text("Une autre offre", encoding="utf-8")
    server = HTTPServer(("127.0.0.1", 0), Site)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def command(path: str) -> tuple[int, str]:
        url = f"http://127.0.0.1:{server.server_port}{path}\n"
        OFFER_URL_PATH.write_text(url, encoding="utf-8")
        code = main([])
        captured = capsys.readouterr()
        return code, captured.out + captured.err

    yield command
    server.shutdown()
    server.server_close()


def test_the_offer_is_written(run):
    code, message = run("/offre")
    assert code == 0
    assert message.startswith("Offre lue, seule : ")
    assert OFFER_PATH.read_text(encoding="utf-8").startswith("Data Analyst H/F\n")


def test_the_encoding_of_the_page_is_respected(run):
    code, message = run("/ancienne")
    assert code == 0
    assert message.startswith("Page entière lue, à trier : ")
    assert "Équipe data" in OFFER_PATH.read_text(encoding="utf-8")


@pytest.mark.parametrize(
    ("path", "message"),
    [("/refus", "n'a pas pu être lue (HTTP Error 403"), ("/pdf", "application/pdf")],
)
def test_a_failure_asks_for_the_text_and_keeps_no_former_offer(run, path, message):
    code, shown = run(path)
    assert code == 1
    assert message in shown
    assert "Colle le texte" in shown
    assert not OFFER_PATH.exists()


def test_without_a_link(run, capsys):
    OFFER_URL_PATH.unlink(missing_ok=True)
    assert main([]) == 1
    assert "Fichier introuvable" in capsys.readouterr().err
