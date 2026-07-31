"""Finds an HR/recruiter/hiring-manager email address for a company, so the outreach flow
can email a real person instead of dropping into an ATS's applicant pile.

Order of attempts:
  1. Local cache (sqlite) — if we've already looked up this domain this month, reuse it.
     Hunter.io's free tier is only 25 lookups/month total, so re-querying the same company
     on every 3-minute scan cycle would burn through your quota in under two hours.
  2. Hunter.io domain-search — free tier, no card required. Returns real people at the
     domain with a department/position field; we filter for HR/recruiting/people-ops roles.
  3. Generic pattern fallback (careers@, hr@, jobs@, talent@) — no API call, but unverified,
     so it's flagged as low-confidence in the WhatsApp preview.

Getting a Hunter.io key: hunter.io -> sign up free -> dashboard shows your API key ->
set HUNTER_API_KEY in .env. (Signup is on you — I can't create accounts on your behalf.)
"""
from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass
from urllib.parse import urlparse

import httpx

from .config import get_settings, load_preferences
from .dedupe import _conn  # reuse the same sqlite file/connection helper
from .models import Job

HR_KEYWORDS = ["recruit", "talent", "people", "hr", "human resource", "hiring", "hiring manager"]

_AGGREGATOR_HOSTS = {
    "boards.greenhouse.io", "jobs.lever.co", "www.workatastartup.com",
    "workatastartup.com", "surelyremote.com", "www.surelyremote.com",
}

_COMPANY_SUFFIXES = re.compile(
    r"\b(inc|llc|ltd|pvt|private|limited|corp|corporation|technologies|tech|labs|group)\b\.?",
    re.IGNORECASE,
)


@dataclass
class Contact:
    email: str
    confidence: int          # 0-100, Hunter's score; 0 for unverified pattern guesses
    source: str               # "hunter" | "pattern_fallback" | "none"
    domain: str


def _ensure_table():
    with _conn() as conn:
        conn.execute(
            """CREATE TABLE IF NOT EXISTS company_contacts (
                domain TEXT PRIMARY KEY,
                email TEXT,
                confidence INTEGER,
                source TEXT,
                looked_up_at TEXT DEFAULT CURRENT_TIMESTAMP
            )"""
        )


def _cache_get(domain: str) -> Contact | None:
    _ensure_table()
    with _conn() as conn:
        row = conn.execute(
            "SELECT email, confidence, source FROM company_contacts WHERE domain = ?", (domain,)
        ).fetchone()
    if not row:
        return None
    return Contact(email=row[0], confidence=row[1], source=row[2], domain=domain)


def _cache_put(contact: Contact) -> None:
    _ensure_table()
    with _conn() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO company_contacts (domain, email, confidence, source) VALUES (?, ?, ?, ?)",
            (contact.domain, contact.email, contact.confidence, contact.source),
        )


def guess_domain(job: Job) -> str | None:
    """Best-effort domain resolution. Most reliable for SurelyRemote (links straight to the
    employer's own career page) and Greenhouse/Lever (company slug usually matches the
    domain root). Least reliable for Work at a Startup, where postings often stay on
    workatastartup.com itself."""
    if job.url:
        host = urlparse(job.url).netloc.lower()
        if host and host not in _AGGREGATOR_HOSTS:
            return host.removeprefix("www.")

    if job.source in ("greenhouse", "lever") and job.company and job.company != "Unknown":
        slug = re.sub(r"[^a-z0-9]", "", job.company.lower())
        if slug:
            return f"{slug}.com"

    if job.company and job.company not in ("Unknown", "Unknown (see listing)"):
        name = _COMPANY_SUFFIXES.sub("", job.company).strip()
        slug = re.sub(r"[^a-z0-9]", "", name.lower())
        if slug:
            return f"{slug}.com"

    return None


def _hunter_domain_search(domain: str, api_key: str) -> Contact | None:
    try:
        resp = httpx.get(
            "https://api.hunter.io/v2/domain-search",
            params={"domain": domain, "api_key": api_key, "limit": 20},
            timeout=15,
        )
        resp.raise_for_status()
    except httpx.HTTPError:
        return None

    emails = resp.json().get("data", {}).get("emails", [])
    if not emails:
        return None

    def _score(e: dict) -> int:
        text = f"{e.get('position') or ''} {e.get('department') or ''}".lower()
        return 2 if any(k in text for k in HR_KEYWORDS) else (1 if e.get("confidence", 0) >= 70 else 0)

    best = max(emails, key=_score)
    if _score(best) == 0:
        return None
    return Contact(email=best["value"], confidence=best.get("confidence", 0), source="hunter", domain=domain)


def _pattern_fallback(domain: str, preferences: dict) -> Contact:
    patterns = preferences.get("sources", {}).get("email_outreach", {}).get(
        "fallback_patterns", ["careers@{domain}"]
    )
    # We can't verify deliverability without burning a Hunter credit, so just offer the
    # first pattern — the WhatsApp preview marks it clearly as an unverified guess.
    email = patterns[0].format(domain=domain)
    return Contact(email=email, confidence=0, source="pattern_fallback", domain=domain)


def find_contact(job: Job) -> Contact | None:
    domain = guess_domain(job)
    if not domain:
        return None

    cached = _cache_get(domain)
    if cached:
        return cached

    settings = get_settings()
    contact = None
    if settings.hunter_api_key:
        contact = _hunter_domain_search(domain, settings.hunter_api_key)

    if not contact:
        preferences = load_preferences()
        contact = _pattern_fallback(domain, preferences)

    _cache_put(contact)
    return contact
