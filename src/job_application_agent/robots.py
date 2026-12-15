"""Read the `robots.txt` of a site: what it forbids to programs (issue #29).

The rules follow RFC 9309. The group that names this program applies,
otherwise the group of every program (`*`). Among the rules that match a
page, the longest one wins, and `Allow` wins a tie. `*` stands for any text
and `$` for the end of the address. The reader of the standard library does
not know these two signs, so a page could be read against the site's will.
"""

import re
from urllib.parse import unquote, urlsplit


def groups_of(text: str) -> list[tuple[list[str], list[tuple[bool, str]]]]:
    """Each group: the programs it names, and its rules (allowed, path)."""
    groups: list[tuple[list[str], list[tuple[bool, str]]]] = []
    naming = False
    for line in text.splitlines():
        key, colon, value = line.partition("#")[0].partition(":")
        key, value = key.strip().lower(), value.strip()
        if not colon:
            continue
        if key == "user-agent":
            if not naming:
                groups.append(([], []))
            groups[-1][0].append(value.lower())
            naming = True
        elif key in ("allow", "disallow"):
            naming = False
            # An empty `Disallow:` forbids nothing.
            if groups and value:
                groups[-1][1].append((key == "allow", value))
    return groups


def matches(rule: str, path: str) -> bool:
    end = rule.endswith("$")
    parts = unquote(rule.removesuffix("$")).split("*")
    pattern = ".*".join(re.escape(part) for part in parts)
    return re.match(pattern + ("$" if end else ""), path, re.DOTALL) is not None


def is_allowed(robots: str, program: str, url: str) -> bool:
    """Whether `program` may read `url`, given the text of `robots.txt`."""
    parts = urlsplit(url)
    path = unquote(parts.path or "/") + (f"?{unquote(parts.query)}" * bool(parts.query))
    groups = groups_of(robots)
    named = [rules for names, rules in groups if program.lower() in names]
    everyone = [rules for names, rules in groups if "*" in names]
    found = [
        (len(rule), allowed)
        for rules in named or everyone
        for allowed, rule in rules
        if matches(rule, path)
    ]
    return max(found)[1] if found else True
