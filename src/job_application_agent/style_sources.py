"""Prepare the sources of the writing style portrait, without any AI call (#76).

The portrait of section 12 of `profil.md` is written by the AI from texts the
user wrote: LinkedIn posts, former cover letters, or both (question 11 of the
onboarding). This module selects and cleans those texts by code, so that the
AI only reads what it needs:

- posts: the 10 most recent posts with text of their own. A repost with no
  text is left out. Emojis, links and hashtags are removed first.

The rules come from the "Writing style" section of `docs/onboarding.md`.
"""

import re
from typing import Any

from job_application_agent.cleaning import clean_post, parse_date

MAX_POSTS = 10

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
