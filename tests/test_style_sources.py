"""Tests for the sources of the writing style portrait (#76).

Every text here is fictional.
"""

import pytest

from job_application_agent.style_sources import (
    MAX_POSTS,
    remove_emojis_links_hashtags,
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
