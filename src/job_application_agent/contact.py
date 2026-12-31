"""Keep the phone and the email of the user away from the AI (issue #103).

The skills read the work files of the profile, so what these files hold is
sent to the AI. It never needs the phone and the email: Python writes them in
`profil.md`, on the CV and on the letter. They are kept in files of their own,
like the secrets of a `.env` file, but written by Python only:

- `archive_contact.json`, taken out of `profile_data.json`;
- `contact.json`, taken out of `profile.json`.

The `deny` rules of `.claude/settings.json` forbid Claude to read them.

The user still corrects both values in `profil.md`, the only source.
"""

import re
from typing import Any

from job_application_agent.language import tr

# `phones` is the list of the archive, `phone` the value kept in `profil.md`.
CONTACT_FIELDS = ("email", "phone", "phones")

_EMAIL = re.compile(r"[^\s@«»<>]+@[^\s@«»<>]+")
# Eight digits or more, with the usual separators: a phone, not a date.
_PHONE = re.compile(r"\+?\(?\d(?:[\s.\-/()]*\d){7,}")
_DATES = re.compile(r"\b(?:19|20)\d{2}-(?:0[1-9]|1[0-2])\b")


def split_contact(profile: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """The profile without the phone and the email, and these values alone."""
    identity = profile["identity"]
    contact = {key: identity[key] for key in CONTACT_FIELDS if key in identity}
    others = {key: item for key, item in identity.items() if key not in contact}
    return {**profile, "identity": others}, contact


def restore_contact(profile: dict[str, Any], contact: dict[str, Any]) -> dict[str, Any]:
    """The whole profile again, for the commands that write the documents."""
    return {**profile, "identity": {**profile["identity"], **contact}}


def hide_contact(text: str) -> str:
    """A text shown in the terminal, which the AI also reads."""
    text = _EMAIL.sub("[email]", text)
    return _PHONE.sub(
        lambda found: (
            found[0] if _DATES.search(found[0]) else tr("[téléphone]", "[phone]")
        ),
        text,
    )
