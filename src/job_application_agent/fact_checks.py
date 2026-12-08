"""Check that the AI texts add no fact to their source (issue #25).

`check-texts` (issue #26) checks the **form** of `work/ai_texts.json`. This
module checks the **facts**, without any AI call: every number and every name
written by the AI must appear in the source text it was written from. An
English text must hold the same numbers and names as its French version.

## Numbers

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

## Names

No list of tools is kept: tools come and go every day, and a niche tool of a
sector would be missing. A word is checked when its **shape** says it is a
name (tool, company, client, place):

- a capital letter inside a sentence: `Scrapy`, `Airflow`, `Yonezawa`;
- capitals inside the word: `PySpark`, `PostgreSQL`, `GitHub`;
- an acronym: `SQL`, `AWS`;
- a digit or a dot inside: `S3`, `GPT-4`, `Node.js`.

The first word of a sentence or of a line is skipped, unless it has one of
the last three shapes: `Développement` is skipped, `PySpark` is checked. A
name passes when the source text or the profile skills hold it, with any
case. A short fixed list of generic words (business acronyms such as `KPI`,
English months, days and languages) never needs a source: these words do not
change over time. Tools such as `SQL` or `ETL` are not in it: they are facts.

Known limit: a plain capitalized tool name at the start of a sentence
(`Python permet…`) is not checked.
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


# --- Names ------------------------------------------------------------------------

# A word starts with a letter or a digit and may hold dots, hyphens, `+` and
# `#` (`Node.js`, `scikit-learn`, `C++`, `C#`). Apostrophes split words, so
# `d'Airflow` gives `d` and `Airflow`; the elided word before an apostrophe
# (`d'`, `L'` of `L'Exemple`) is never a name.
_WORD_TOKEN = re.compile(r"[^\W_][\w.+#-]*")
_SENTENCE_END = set(".!?:•–—")
_INNER_CAPITAL = re.compile(r"[a-zà-ÿ][A-ZÀ-Þ]")
_INNER_DIGIT_OR_DOT = re.compile(r"[^\W\d_][\d.]|\d[^\W\d_]|-\d")

# Generic words that never need a source. Keep them stable: no tool here.
_GENERIC_ACRONYMS = (
    "AI IA API B2B B2C BI CEO CFO COO CRM CTO DSI ERP HR RH IT KPI KPIs ML MVP "
    "NLP PME POC ROI SaaS SME UI UX"
)
_GENERIC_CALENDAR = (
    "January February March April May June July August September October "
    "November December Monday Tuesday Wednesday Thursday Friday Saturday Sunday"
)
_GENERIC_LANGUAGES = (
    "English French Spanish German Italian Portuguese Japanese Chinese Arabic "
    "Dutch Russian Korean"
)
GENERIC_WORDS = {
    word.casefold()
    for words in (_GENERIC_ACRONYMS, _GENERIC_CALENDAR, _GENERIC_LANGUAGES)
    for word in words.split()
}


def _tokens(text: str | None) -> list[tuple[str, bool]]:
    """Each word of `text`, with `True` when it starts a sentence or a line."""
    if not text:
        return []
    found = []
    for match in _WORD_TOKEN.finditer(text):
        if text[match.end() : match.end() + 1] in ("'", "’"):
            continue
        word = match.group().rstrip(".-")
        before = text[: match.start()]
        gap = before[len(before.rstrip()) :]
        previous = before.rstrip()[-1:]
        starts = not previous or "\n" in gap or previous in _SENTENCE_END
        found.append((word, starts))
    return found


def _has_technical_shape(word: str) -> bool:
    """`PySpark`, `SQL`, `S3`, `GPT-4` or `Node.js`, but not `Airflow`."""
    letters = [char for char in word if char.isalpha()]
    acronym = len(letters) >= 2 and all(char.isupper() for char in letters)
    return bool(
        acronym or _INNER_CAPITAL.search(word) or _INNER_DIGIT_OR_DOT.search(word)
    )


def name_candidates(text: str | None) -> list[str]:
    """The words of `text` shaped like a name, in order, without duplicates.

    `"Pipeline Airflow et PySpark sur S3."` gives `["Airflow", "PySpark", "S3"]`:
    `Pipeline` starts the sentence.
    """
    names: list[str] = []
    for word, starts in _tokens(text):
        if not any(char.isalpha() for char in word):
            continue
        technical = _has_technical_shape(word)
        capitalized = word[0].isupper()
        if (technical or (capitalized and not starts)) and word not in names:
            names.append(word)
    return names


def invented_names(
    text: str | None, source: str | None, known: list[str] | tuple = ()
) -> list[str]:
    """The names of `text` that neither `source` nor `known` hold, in order.

    `known` is the list of the profile skills. The comparison ignores case:
    `Airflow` passes if the source says `airflow`.
    """
    allowed = {word.casefold() for word, _ in _tokens(source)}
    for name in known:
        allowed |= {word.casefold() for word, _ in _tokens(name)}
    return [
        name
        for name in name_candidates(text)
        if name.casefold() not in allowed and name.casefold() not in GENERIC_WORDS
    ]


def names_differ(french: str | None, english: str | None) -> tuple[list, list]:
    """The names only in the French text, and those only in the English one.

    `("Tableaux Power BI pour Exemple SA", "Power BI dashboards")` gives
    `(["Exemple", "SA"], [])`: the client was lost in the translation.
    """
    return invented_names(french, english), invented_names(english, french)
