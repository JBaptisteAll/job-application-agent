"""Tests for the links of job offers (issue #29). Every offer is fictional."""

import pytest

from job_application_agent.offer_links import clean_url, same_offer

LINKEDIN = "https://www.linkedin.com/jobs/view/4400000001/"
INDEED = "https://fr.indeed.com/viewjob?jk=abc123def456"


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        (LINKEDIN, LINKEDIN),
        (f"{LINKEDIN}?alternateChannel=search&trackingId=k9%3D%3D", LINKEDIN),
        ("https://fr.linkedin.com/jobs/view/data-analyst-at-a-4400000001", LINKEDIN),
        (
            "https://www.linkedin.com/jobs/search/?currentJobId=4400000001&geoId=1",
            LINKEDIN,
        ),
        ("https://www.linkedin.com/jobs/", "https://www.linkedin.com/jobs/"),
        (f"{INDEED}&tk=1abc&from=serp", INDEED),
        ("https://fr.indeed.com/jobs?q=data&vjk=abc123def456", INDEED),
        ("https://a.com/offre?id=3&b=", "https://a.com/offre?id=3&b="),
        ("https://a.com/offre?utm_source=x&id=3&gclid=y", "https://a.com/offre?id=3"),
        ("https://a.com/offre?UTM_Medium=x#/poste/3", "https://a.com/offre#/poste/3"),
        (" https://a.com/o ", "https://a.com/o"),
        ("https://notlinkedin.com/jobs/view/1", "https://notlinkedin.com/jobs/view/1"),
    ],
)
def test_clean_url(url, expected):
    assert clean_url(url) == expected
    assert clean_url(expected) == expected


@pytest.mark.parametrize(
    ("first", "second", "expected"),
    [
        (LINKEDIN, f"{LINKEDIN}?refId=1", True),
        (LINKEDIN, LINKEDIN.replace("1/", "2/"), False),
        (INDEED, INDEED.replace("fr.", "www."), True),
        (LINKEDIN, INDEED, False),
        (LINKEDIN, "https://a.com/1", None),
        ("https://a.com/1", "https://a.com/1", None),
    ],
)
def test_same_offer(first, second, expected):
    assert same_offer(first, second) is expected
