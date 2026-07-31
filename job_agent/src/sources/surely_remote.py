"""SurelyRemote.com — curated remote job board.

No public API. Listings link straight through to each employer's own career page, so the
actual "apply" almost always ends up on a Greenhouse/Lever/Workday page rather than on
SurelyRemote itself — good for automation since the risky part (login/anti-bot) happens on
the employer's ATS, not on SurelyRemote.

This module does a read-only fetch of the public listings page filtered to your roles.
If the destination link resolves to a Greenhouse or Lever URL, the orchestrator can hand it
to sources/greenhouse_lever.py's fetch functions directly.
"""
from __future__ import annotations

import httpx
from bs4 import BeautifulSoup

from ..models import Job

LISTING_URL = "https://surelyremote.com/jobs"

ROLE_KEYWORDS = [
    "devops", "platform", "site reliability", "sre", "mlops", "aiops",
    "forward deployed", "applied ai", "infrastructure",
]


def _matches_roles(title: str) -> bool:
    t = title.lower()
    return any(k in t for k in ROLE_KEYWORDS)


def scan(preferences: dict) -> list[Job]:
    cfg = preferences.get("sources", {}).get("surely_remote", {})
    if not cfg.get("enabled"):
        return []
    headers = {"User-Agent": "Mozilla/5.0 (compatible; personal-job-agent/1.0)"}
    try:
        resp = httpx.get(LISTING_URL, headers=headers, timeout=15, follow_redirects=True)
        resp.raise_for_status()
    except httpx.HTTPError:
        return []

    soup = BeautifulSoup(resp.text, "html.parser")
    jobs: list[Job] = []
    for card in soup.select("a[href]"):
        title = card.get_text(strip=True)
        href = card["href"]
        if not title or not _matches_roles(title):
            continue
        url = href if href.startswith("http") else f"https://surelyremote.com{href}"
        jobs.append(
            Job(
                id=f"surelyremote:{url}",
                source="surely_remote",
                title=title,
                company="Unknown (see listing)",
                location="Remote",
                url=url,
                description=title,
                risk="low",
            )
        )
    return jobs
