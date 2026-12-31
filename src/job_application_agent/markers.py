"""The marks of the profile files that never reach a document (issue #55).

The same words are used in French and in English, so the tool, the AI and the
user write one mark only, whatever the interface language:

- `[INCOMPLETE]`: a value is missing;
- `[INVISIBLE]`: a value that the user wants to hide;
- `[XX ?]`: a result whose figure is missing;
- `N/A`: nothing to say.

The former French marks are still read, so a profile written before keeps
working: a value hidden by the user can never come back on a CV.
"""

import re
import unicodedata

TO_COMPLETE = "[INCOMPLETE]"
HIDDEN = "[INVISIBLE]"
MISSING_FIGURE = "[XX ?]"
NONE = "N/A"

PLACEHOLDERS = [TO_COMPLETE, HIDDEN, MISSING_FIGURE]

# The common word first, then what was written before #55.
FORMS = {
    TO_COMPLETE: [TO_COMPLETE, "[INCOMPLET]", "[À COMPLÉTER]"],
    HIDDEN: [HIDDEN, "[NE PAS AFFICHER]"],
    MISSING_FIGURE: [MISSING_FIGURE, "[CHIFFRE ?]"],
}
NONE_FORMS = [NONE, "aucun", "none"]
# `[XX]`, `[XX?]` and `[XX %]` are all `[XX ?]`.
_FIGURE = re.compile(r"\[xx\b[^\]\n]*\]")


def normalized(text: str) -> str:
    """`text` ready to be compared: no accent, no case, simple spaces."""
    text = unicodedata.normalize("NFD", text.replace("’", "'"))
    text = "".join(char for char in text if not unicodedata.combining(char))
    return " ".join(text.split()).casefold()


def compared(text: str) -> str:
    """`text` with the marks written in one way: `[ XX % ]` gives `[xx ?]`."""
    text = normalized(text).replace("[ ", "[").replace(" ]", "]")
    return _FIGURE.sub("[xx ?]", text.replace("chiffre?", "chiffre ?"))


_FORMS = {mark: [normalized(form) for form in forms] for mark, forms in FORMS.items()}
# Real words, unlike the former marks: a company may be called « Invisible ».
_WORDS = {"[incomplete]", "[incomplet]", "[invisible]", "[xx ?]"}
_NONE = {normalized(form) for form in NONE_FORMS}


def has_placeholder(text: str, placeholders: list[str] | None = None) -> bool:
    """Whether `text` holds a mark, in its common or its former form."""
    found = compared(text)
    return any(
        form in found
        for mark in (PLACEHOLDERS if placeholders is None else placeholders)
        for form in _FORMS[mark]
    )


def count_placeholder(text: str, placeholder: str) -> int:
    """How many times `text` holds a mark, whatever its form."""
    found = compared(text)
    return sum(found.count(form) for form in _FORMS[placeholder])


def is_marked(text: str, placeholder: str) -> bool:
    """Whether the whole value is this mark, with or without its brackets.

    Without brackets, the common words only count in capitals: `INVISIBLE` is
    the mark, « Invisible » may be the name of a company.
    """
    bare = text.strip("`*_. \t\n")
    value = compared(bare)
    form = f"[{value.strip('[] ')}]"
    if form not in _FORMS[placeholder]:
        return False
    bracketed = "[" in value or "]" in value
    return form not in _WORDS or bracketed or bare.isupper()


def is_none(text: str) -> bool:
    """`N/A`, or the former `aucun`."""
    return normalized(text).strip("`*_[]. ") in _NONE


def is_hidden(text: str) -> bool:
    """Whether the user chose `[INVISIBLE]` for this value."""
    return is_marked(text, HIDDEN)


def is_empty(text: str) -> bool:
    """Whether the whole value means "nothing to show"."""
    if not normalized(text).strip("`*_[]. "):
        return True
    return is_none(text) or any(is_marked(text, mark) for mark in PLACEHOLDERS)
