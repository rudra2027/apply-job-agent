"""Y Combinator's "Work at a Startup" board (workatastartup.com).

No public API, so this does a light, low-frequency, read-only page fetch of the public
job search results (no login) and parses out listings. Respect robots.txt and don't crank
the frequency on this one independent of the global scan interval — it's a small site run
by YC, not a hardened ATS, so it's more susceptible to being rate-limited or blocking a
scraping user-agent outright.

Applying still requires a YC/Work-at-a-Startup account login, so treat "apply" here as
notify-only unless you add authenticated Playwright automation — not built out in this
scaffold since YC's own terms discourage automated applications more strongly than
Greenhouse/Lever-hosted postings.
"""
from __future__ import annotations

import httpx
from bs4 import BeautifulSoup

from ..models import Job

SEARCH_URL = "https://www.workatastartup.com/companies?role=engineering&remote=true"

ROLE_KEYWORDS = [
    "devops", "platform", "site reliability", "sre", "mlops", "aiops",
    "forward deployed", "applied ai", "infrastructure",
]


def _matches_roles(title: str) -> bool:
    t = title.lower()
    return any(k in t for k in ROLE_KEYWORDS)


def scan(preferences: dict) -> list[Job]:
    cfg = preferences.get("sources", {}).get("work_at_a_startup", {})
    if not cfg.get("enabled"):
        return []
    headers = {"User-Agent": "Mozilla/5.0 (compatible; personal-job-agent/1.0)"}
    try:
        resp = httpx.get(SEARCH_URL, headers=headers, timeout=15, follow_redirects=True)
        resp.raise_for_status()
    except httpx.HTTPError:
        return []

    # NOTE: workatastartup.com renders listings client-side via JS in places; this static
    # parse will only pick up server-rendered content. If it comes back empty, swap this
    # fetch for the Playwright-based renderer used in sources/linkedin.py as a template.
    soup = BeautifulSoup(resp.text, "html.parser")
    jobs: list[Job] = []
    for card in soup.select("[class*='job'], [class*='listing']"):
        title_el = card.find(["h2", "h3", "a"])
        if not title_el:
            continue
        title = title_el.get_text(strip=True)
        if not title or not _matches_roles(title):
            continue
        link_el = card.find("a", href=True)
        url = f"https://www.workatastartup.com{link_el['href']}" if link_el else SEARCH_URL
        jobs.append(
            Job(
                id=f"yc:{url}",
                source="work_at_a_startup",
                title=title,
                company=card.get("data-company", "Unknown"),
                location="Remote",
                url=url,
                description=card.get_text(" ", strip=True)[:1500],
                risk="low",
            )
        )
    return jobs
