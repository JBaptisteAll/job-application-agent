"""Clean the link of a job offer, so that it is recognised later (issue #29).

A link copied from LinkedIn holds tracking codes that change at each visit.
LinkedIn and Indeed give each offer a number: the link is rebuilt from it, and
the number is enough to find the offer again. On another site, only the known
tracking codes are removed, since the rest may hold the number of the offer.
"""

import re
from urllib.parse import parse_qs, parse_qsl, urlencode, urlsplit, urlunsplit

TRACKING = re.compile(
    r"(utm_.*|gclid|fbclid|msclkid|trk|trackingid|refid|mc_cid|mc_eid|_ga|_gl)",
    re.IGNORECASE,
)
LINKEDIN_PATH = re.compile(r"/jobs/view/(?:[^/]*-)?(\d+)/?")


def is_site(host: str, site: str) -> bool:
    return host == site or host.endswith(f".{site}")


def offer_number(url: str) -> tuple[str, str] | None:
    """The site and the number of an offer, for LinkedIn and Indeed."""
    parts = urlsplit(url)
    host, query = (parts.hostname or "").lower(), parse_qs(parts.query)
    if is_site(host, "linkedin.com"):
        found = LINKEDIN_PATH.fullmatch(parts.path)
        number = found[1] if found else query.get("currentJobId", [""])[0]
        return ("linkedin", number) if number.isdecimal() else None
    if is_site(host, "indeed.com") or is_site(host, "indeed.fr"):
        number = (query.get("jk") or query.get("vjk") or [""])[0]
        return ("indeed", number) if number.isalnum() else None
    return None


def clean_url(url: str) -> str:
    """The shortest link that still opens the offer."""
    parts = urlsplit(url.strip())
    number = offer_number(url.strip())
    if number and number[0] == "linkedin":
        return f"https://www.linkedin.com/jobs/view/{number[1]}/"
    if number:
        return f"https://{(parts.hostname or '').lower()}/viewjob?jk={number[1]}"
    pairs = parse_qsl(parts.query, keep_blank_values=True)
    kept = [(key, value) for key, value in pairs if not TRACKING.fullmatch(key)]
    if len(kept) == len(pairs):
        return url.strip()
    return urlunsplit(parts._replace(query=urlencode(kept)))


def same_offer(first: str, second: str) -> bool | None:
    """Whether two links open the same offer, by its number.

    None when one of the links has no known number.
    """
    numbers = offer_number(first), offer_number(second)
    return None if None in numbers else numbers[0] == numbers[1]
