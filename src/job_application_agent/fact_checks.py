"""Check that the AI texts add no fact to their source (issue #25).

`check-texts` (issue #26) checks the **form** of `work/ai_texts.json`. This
module checks the **facts**, without any AI call: every number written by the
AI must appear in the source text it was written from. An English text must
hold the same numbers as its French version.

The same number can be written in many ways. Before comparing, each number is
normalized, so these give the same value:

- `825 000`, `825,000`, `825.000` and `825000` give `825000`;
- `30 %` and `30%` give `30` (the sign is not part of the number);
- `1,5` and `1.5` give `1.5`, and `1,50` gives `1.5` too.

A group of exactly three digits after a comma or a dot is read as thousands
(`1,500` is `1500`), any other group as decimals (`1,5` is `1.5`).

Known limits, documented on purpose: numbers written in words (`trois`,
`three`) and abbreviations such as `825k` are not understood. `825k` gives
`825`, which is flagged for review if the source says `825 000`.

A digit glued to a letter is part of a name, not a number: `S3`, `GPT4` or
`Python3` give no number. Names are checked separately.
"""

import re

# A number with thousands separators (space, non-breaking spaces, comma, dot)
# followed by optional decimals, or a plain number with optional decimals.
# It never starts or ends inside a word or another number.
_NUMBER = re.compile(
    r"(?<![\w.,])"
    r"(?:\d{1,3}(?:[   ,.]\d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)?)"
    r"(?![\w]|[.,]\d)"
)
_THOUSANDS = re.compile(r"[   ,.](?=\d{3}(?:\D|$))")


def normalize_number(raw: str) -> str:
    """`"825 000"` gives `"825000"`, `"1,50"` gives `"1.5"`, `"007"` gives `"7"`."""
    # Thousands separators: a separator followed by exactly three digits.
    digits = _THOUSANDS.sub("", raw)
    integer, _, decimals = digits.replace(",", ".").partition(".")
    integer = integer.lstrip("0") or "0"
    decimals = decimals.rstrip("0")
    return f"{integer}.{decimals}" if decimals else integer


def extract_numbers(text: str | None) -> set[str]:
    """Every number of `text`, normalized.

    `"Plus de 825 000 lignes, +30 % en 2023"` gives `{"825000", "30", "2023"}`.
    """
    if not text:
        return set()
    return {normalize_number(match) for match in _NUMBER.findall(text)}


def invented_numbers(text: str | None, source: str | None) -> list[str]:
    """The numbers of `text` that `source` does not hold, sorted.

    `invented_numbers("plus de 825 000 lignes", "825 000+ lignes")` gives `[]`:
    the number is reworded, not invented.
    """
    return sorted(extract_numbers(text) - extract_numbers(source), key=_sort_key)


def numbers_differ(french: str | None, english: str | None) -> tuple[list, list]:
    """The numbers only in the French text, and those only in the English one.

    A translation keeps every number: `("12 tableaux", "12 dashboards")` gives
    `([], [])`.
    """
    fr, en = extract_numbers(french), extract_numbers(english)
    return sorted(fr - en, key=_sort_key), sorted(en - fr, key=_sort_key)


def _sort_key(number: str) -> float:
    return float(number)
