"""Tests for the sources of the writing style portrait (#76).

Every text here is fictional.
"""

import json
import os
import zipfile

import pytest

from job_application_agent.paths import (
    ANSWERS_PATH,
    ARCHIVE_FOLDER,
    COVER_LETTERS_FOLDER,
    STYLE_SOURCES_PATH,
)
from job_application_agent.style_sources import (
    MAX_LETTERS,
    MAX_POSTS,
    letter_body,
    main,
    remove_emojis_links_hashtags,
    select_letters,
    select_posts,
)


def share(date: str, text: str) -> dict[str, str]:
    return {"Date": date, "ShareCommentary": text}


# --- Cleaning -------------------------------------------------------------


@pytest.mark.parametrize(
    "raw",
    [
        "Belle journée 🚀",
        "Belle journée ✅",
        "Belle journée 👍🏽",
        "Belle journée 👨‍💻",
        "Belle journée ⭐️",
        "Belle journée 🇫🇷",
    ],
)
def test_emojis_are_removed(raw):
    assert remove_emojis_links_hashtags(raw) == "Belle journée"


def test_usual_symbols_are_kept():
    assert remove_emojis_links_hashtags("Avant → après, 50 %") == "Avant → après, 50 %"


@pytest.mark.parametrize(
    "raw",
    [
        "Mon article : https://example.com/article?id=3",
        "Mon article : http://example.com",
        "Mon article : www.example.com/page",
    ],
)
def test_links_are_removed(raw):
    assert remove_emojis_links_hashtags(raw) == "Mon article :"


def test_a_line_of_hashtags_is_removed():
    raw = "Une phrase de fin.\n\n#data #sql #python"
    assert remove_emojis_links_hashtags(raw) == "Une phrase de fin."


def test_a_line_of_hashtags_with_separators_is_removed():
    raw = "Une phrase.\n#data, #sql · #python"
    assert remove_emojis_links_hashtags(raw) == "Une phrase."


def test_a_hashtag_inside_a_sentence_keeps_its_word():
    raw = "J'ai appris #Python cette année."
    assert remove_emojis_links_hashtags(raw) == "J'ai appris Python cette année."


def test_accented_hashtags_keep_their_word():
    assert remove_emojis_links_hashtags("Vive la #qualité !") == "Vive la qualité !"


def test_paragraphs_are_kept_and_extra_blank_lines_removed():
    raw = "Premier.\n\n\n\nSecond 🎉\n\n#fin"
    assert remove_emojis_links_hashtags(raw) == "Premier.\n\nSecond"


# --- Selection ------------------------------------------------------------


def test_a_repost_without_text_is_left_out():
    shares = [share("2026-11-10 08:00:00", ""), share("2026-11-09 08:00:00", "Bravo.")]
    assert [post["text"] for post in select_posts(shares)] == ["Bravo."]


def test_a_post_with_only_emojis_and_hashtags_is_left_out():
    shares = [share("2026-11-10 08:00:00", "🎉👏\n#bravo #team")]
    assert select_posts(shares) == []


def test_a_short_post_is_kept():
    shares = [share("2026-11-10 08:00:00", "Merci pour ce partage, très utile.")]
    assert select_posts(shares) == [
        {"date": "2026-11-10", "text": "Merci pour ce partage, très utile."}
    ]


def test_posts_are_sorted_from_the_most_recent():
    shares = [
        share("2026-01-05 10:00:00", "Ancien."),
        share("2026-11-10 08:00:00", "Récent."),
        share("2026-06-01 09:00:00", "Milieu."),
    ]
    assert [post["text"] for post in select_posts(shares)] == [
        "Récent.",
        "Milieu.",
        "Ancien.",
    ]


def test_only_the_most_recent_posts_are_kept():
    shares = [
        share(f"2026-01-{day:02d} 10:00:00", f"Post {day}.") for day in range(1, 16)
    ]
    posts = select_posts(shares)
    assert len(posts) == MAX_POSTS == 10
    assert posts[0]["text"] == "Post 15."
    assert posts[-1]["text"] == "Post 6."


def test_line_breaks_of_the_export_are_repaired():
    shares = [share("2026-11-10 08:00:00", 'Premier."\n"Second.')]
    assert select_posts(shares)[0]["text"] == "Premier.\nSecond."


def test_no_shares_gives_no_posts():
    assert select_posts([]) == []


# --- Letters --------------------------------------------------------------

LETTER = """Camille Martin
12 rue des Lilas, 75011 Paris

Société Fictive
Paris, le 3 mars 2026

Objet : candidature au poste de Data Analyst

Madame, Monsieur,

Premier paragraphe de la lettre.

Deuxième paragraphe de la lettre.

Je vous prie d'agréer mes salutations distinguées.

Camille Martin"""

BODY = """Premier paragraphe de la lettre.

Deuxième paragraphe de la lettre.

Je vous prie d'agréer mes salutations distinguées.

Camille Martin"""


def write_docx(path, text: str) -> None:
    import docx

    document = docx.Document()
    for line in text.splitlines():
        document.add_paragraph(line)
    document.save(str(path))


def write_pdf(path, text: str) -> None:
    """Write a minimal one-page PDF holding `text` (no extra library)."""

    def escape(line: str) -> str:
        return line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    lines = text.splitlines()
    stream = "BT /F1 11 Tf 50 800 Td 14 TL " + " ".join(
        f"({escape(line)}) Tj T*" for line in lines
    )
    stream += " ET"
    data = stream.encode("cp1252")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        (
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
            b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>"
        ),
        (
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica "
            b"/Encoding /WinAnsiEncoding >>"
        ),
        b"<< /Length %d >>\nstream\n" % len(data) + data + b"\nendstream",
    ]
    output = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(output))
        output += b"%d 0 obj\n" % number + body + b"\nendobj\n"
    xref = len(output)
    output += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    output += b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    output += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (
        len(objects) + 1,
        xref,
    )
    path.write_bytes(bytes(output))


def test_the_body_starts_after_the_salutation_and_runs_to_the_end():
    assert letter_body(LETTER) == (BODY, "salutation")


@pytest.mark.parametrize(
    "salutation",
    ["Madame, Monsieur,", "Bonjour,", "Chère Madame,", "Dear Hiring Manager,"],
)
def test_usual_salutations_are_found(salutation):
    text = f"En-tête\n{salutation}\nLe corps."
    assert letter_body(text) == ("Le corps.", "salutation")


def test_without_salutation_the_body_starts_after_the_subject():
    text = "En-tête\nObjet : candidature\nLe corps.\nLa fin."
    assert letter_body(text) == ("Le corps.\nLa fin.", "subject")


def test_an_english_subject_is_found():
    text = "Header\nSubject: application\nThe body."
    assert letter_body(text) == ("The body.", "subject")


def test_without_salutation_nor_subject_the_whole_text_is_kept():
    text = "Un texte sans formule.\nLa suite."
    assert letter_body(text) == (text, "none")


def test_a_long_sentence_starting_like_a_salutation_is_not_one():
    text = (
        "En-tête\nBonjour à toutes les équipes qui liront cette phrase bien trop "
        "longue pour être une formule d'appel.\nObjet : test\nLe corps."
    )
    assert letter_body(text) == ("Le corps.", "subject")


def test_a_docx_letter_is_read(tmp_path):
    write_docx(tmp_path / "lettre.docx", LETTER)
    letters, skipped = select_letters(tmp_path)
    assert letters == [{"file": "lettre.docx", "start": "salutation", "text": BODY}]
    assert skipped == []


def test_a_pdf_letter_is_read(tmp_path):
    write_pdf(tmp_path / "lettre.pdf", LETTER)
    letters, _ = select_letters(tmp_path)
    assert letters[0]["start"] == "salutation"
    assert letters[0]["text"].startswith("Premier paragraphe de la lettre.")
    assert letters[0]["text"].endswith("Camille Martin")


def test_only_the_most_recent_letters_are_kept(tmp_path):
    for number in range(1, 8):
        path = tmp_path / f"lettre_{number}.docx"
        write_docx(path, f"Bonjour,\nLettre {number}.")
        os.utime(path, (number * 1000, number * 1000))
    letters, _ = select_letters(tmp_path)
    assert len(letters) == MAX_LETTERS == 5
    assert [letter["file"] for letter in letters] == [
        "lettre_7.docx",
        "lettre_6.docx",
        "lettre_5.docx",
        "lettre_4.docx",
        "lettre_3.docx",
    ]


def test_other_formats_are_listed_as_skipped(tmp_path):
    (tmp_path / "ancienne.doc").write_bytes(b"old format")
    (tmp_path / "README.md").write_text("Dossier des lettres.", encoding="utf-8")
    letters, skipped = select_letters(tmp_path)
    assert letters == []
    assert skipped == [
        {"file": "ancienne.doc", "reason": "format non lu (PDF ou DOCX)"}
    ]


def test_a_broken_file_is_listed_as_skipped(tmp_path):
    (tmp_path / "abimee.docx").write_bytes(b"not a docx")
    letters, skipped = select_letters(tmp_path)
    assert letters == []
    assert skipped == [{"file": "abimee.docx", "reason": "fichier illisible"}]


def test_a_pdf_without_text_is_listed_as_skipped(tmp_path):
    write_pdf(tmp_path / "scan.pdf", "")
    letters, skipped = select_letters(tmp_path)
    assert letters == []
    assert skipped == [{"file": "scan.pdf", "reason": "aucun texte (PDF scanné ?)"}]


def test_links_are_removed_from_letters(tmp_path):
    write_docx(
        tmp_path / "lettre.docx", "Bonjour,\nMon portfolio : https://example.com"
    )
    letters, _ = select_letters(tmp_path)
    assert letters[0]["text"] == "Mon portfolio :"


def test_an_empty_or_missing_folder_gives_nothing(tmp_path):
    assert select_letters(tmp_path) == ([], [])
    assert select_letters(tmp_path / "absent") == ([], [])


# --- Command --------------------------------------------------------------

SHARES_CSV = (
    "Date,ShareLink,ShareCommentary,SharedUrl,MediaUrl,Visibility\n"
    '2026-11-10 08:00:00,link,"Un post récent #data 🚀",,,MEMBER_NETWORK\n'
    "2026-11-09 08:00:00,link,,https://example.com,,MEMBER_NETWORK\n"
)


def write_archive(path, shares: str = SHARES_CSV) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("Profile.csv", "First Name,Last Name\nCamille,Martin\n")
        archive.writestr("Shares.csv", shares)


def write_answer(answer: str) -> None:
    ANSWERS_PATH.parent.mkdir(parents=True, exist_ok=True)
    ANSWERS_PATH.write_text(
        json.dumps({"style_sources": answer}, ensure_ascii=False), encoding="utf-8"
    )


@pytest.fixture
def in_tmp(tmp_path, monkeypatch):
    """Run the command in an empty folder, like a fresh clone."""
    monkeypatch.chdir(tmp_path)
    COVER_LETTERS_FOLDER.mkdir(parents=True)
    return tmp_path


def run(capsys) -> tuple[int, str, dict]:
    code = main([])
    output = capsys.readouterr().out
    data = (
        json.loads(STYLE_SOURCES_PATH.read_text(encoding="utf-8"))
        if STYLE_SOURCES_PATH.exists()
        else {}
    )
    return code, output, data


def test_posts_only(in_tmp, capsys):
    write_answer("posts")
    write_archive(ARCHIVE_FOLDER / "export.zip")
    write_docx(COVER_LETTERS_FOLDER / "lettre.docx", LETTER)
    code, output, data = run(capsys)
    assert code == 0
    assert data["ready"] is True
    assert data["posts"] == [{"date": "2026-11-10", "text": "Un post récent data"}]
    assert data["letters"] == []
    assert "1 post(s) et 0 lettre(s) retenus" in output


def test_letters_only(in_tmp, capsys):
    write_answer("lettres")
    write_docx(COVER_LETTERS_FOLDER / "lettre.docx", LETTER)
    code, output, data = run(capsys)
    assert code == 0
    assert data["posts"] == []
    assert [letter["text"] for letter in data["letters"]] == [BODY]
    assert "0 post(s) et 1 lettre(s) retenus" in output


def test_both_sources(in_tmp, capsys):
    write_answer("les deux")
    write_archive(ARCHIVE_FOLDER / "export.zip")
    write_docx(COVER_LETTERS_FOLDER / "lettre.docx", LETTER)
    _, output, data = run(capsys)
    assert len(data["posts"]) == 1
    assert len(data["letters"]) == 1
    assert "1 post(s) et 1 lettre(s) retenus" in output


def test_no_style_writes_nothing_and_removes_an_old_file(in_tmp, capsys):
    write_answer("aucun")
    STYLE_SOURCES_PATH.write_text("{}", encoding="utf-8")
    code, output, _ = run(capsys)
    assert code == 0
    assert not STYLE_SOURCES_PATH.exists()
    assert "aucun portrait demandé" in output


def test_letters_asked_but_folder_empty_is_reported_without_blocking(in_tmp, capsys):
    write_answer("lettres")
    code, output, data = run(capsys)
    assert code == 0
    assert data["ready"] is False
    assert "Aucune lettre lue dans user_data/cover_letters/" in output
    assert "pas de portrait pour l'instant" in output


def test_both_with_no_letters_uses_the_posts(in_tmp, capsys):
    write_answer("les deux")
    write_archive(ARCHIVE_FOLDER / "export.zip")
    _, output, data = run(capsys)
    assert data["ready"] is True
    assert "Aucune lettre lue" in output
    assert "1 post(s) et 0 lettre(s) retenus" in output


def test_posts_asked_but_no_archive_is_reported_without_blocking(in_tmp, capsys):
    write_answer("posts")
    code, output, data = run(capsys)
    assert code == 0
    assert data["ready"] is False
    assert "Posts non lus : Aucune archive trouvée" in output


def test_posts_asked_but_only_reposts_is_reported(in_tmp, capsys):
    write_answer("posts")
    shares = "Date,ShareCommentary\n2026-11-09 08:00:00,\n"
    write_archive(ARCHIVE_FOLDER / "export.zip", shares)
    _, output, data = run(capsys)
    assert data["ready"] is False
    assert "Aucun post avec ton propre texte" in output


def test_skipped_letters_and_missing_body_are_reported(in_tmp, capsys):
    write_answer("lettres")
    (COVER_LETTERS_FOLDER / "ancienne.doc").write_bytes(b"old")
    write_docx(COVER_LETTERS_FOLDER / "sans_formule.docx", "Un texte.\nLa suite.")
    _, output, data = run(capsys)
    assert "Lettre ignorée : ancienne.doc (format non lu (PDF ou DOCX))" in output
    assert "Corps non détecté, lettre gardée en entier : sans_formule.docx" in output
    assert data["letters"][0]["start"] == "none"


def test_missing_answers_stop_with_a_clear_message(in_tmp, capsys):
    assert main([]) == 1
    assert "Réponses introuvables" in capsys.readouterr().err


def test_an_archive_given_as_argument_is_used(in_tmp, capsys):
    write_answer("posts")
    write_archive(in_tmp / "ailleurs" / "export.zip")
    assert main([str(in_tmp / "ailleurs" / "export.zip")]) == 0
    data = json.loads(STYLE_SOURCES_PATH.read_text(encoding="utf-8"))
    assert len(data["posts"]) == 1
