"""Greenhouse + Lever job boards — public, unauthenticated JSON APIs, no ToS conflict.

These are the two most common ATS platforms for tech companies. Both expose a free,
public, read-only JSON endpoint per company (no API key needed):
  Greenhouse: https://boards-api.greenhouse.io/v1/boards/<company>/jobs
  Lever:      https://api.lever.co/v0/postings/<company>?mode=json

Add company slugs to config/preferences.yaml -> sources.greenhouse_lever.{greenhouse_companies,
lever_companies}. Find a company's slug from its careers page URL, e.g.
boards.greenhouse.io/stripe -> "stripe", jobs.lever.co/netflix -> "netflix".
"""
from __future__ import annotations

import re

import httpx

from ..models import Job

ROLE_KEYWORDS = [
    "devops", "platform engineer", "site reliability", "sre", "mlops", "aiops",
    "forward deployed", "applied ai engineer", "infrastructure engineer",
]


def _matches_roles(title: str) -> bool:
    t = title.lower()
    return any(k in t for k in ROLE_KEYWORDS)


def fetch_greenhouse(company_slug: str) -> list[Job]:
    url = f"https://boards-api.greenhouse.io/v1/boards/{company_slug}/jobs?content=true"
    try:
        resp = httpx.get(url, timeout=15)
        resp.raise_for_status()
    except httpx.HTTPError:
        return []
    jobs = []
    for j in resp.json().get("jobs", []):
        title = j.get("title", "")
        if not _matches_roles(title):
            continue
        content = re.sub("<[^<]+?>", " ", j.get("content", ""))  # strip HTML
        jobs.append(
            Job(
                id=f"greenhouse:{company_slug}:{j['id']}",
                source="greenhouse",
                title=title,
                company=company_slug,
                location=(j.get("location") or {}).get("name", "Unknown"),
                url=j.get("absolute_url", ""),
                description=content.strip(),
                risk="low",
            )
        )
    return jobs


def fetch_lever(company_slug: str) -> list[Job]:
    url = f"https://api.lever.co/v0/postings/{company_slug}?mode=json"
    try:
        resp = httpx.get(url, timeout=15)
        resp.raise_for_status()
    except httpx.HTTPError:
        return []
    jobs = []
    for j in resp.json():
        title = j.get("text", "")
        if not _matches_roles(title):
            continue
        desc = j.get("descriptionPlain") or re.sub("<[^<]+?>", " ", j.get("description", ""))
        jobs.append(
            Job(
                id=f"lever:{company_slug}:{j['id']}",
                source="lever",
                title=title,
                company=company_slug,
                location=(j.get("categories") or {}).get("location", "Unknown"),
                url=j.get("hostedUrl", ""),
                description=desc.strip(),
                risk="low",
            )
        )
    return jobs


def scan(preferences: dict) -> list[Job]:
    cfg = preferences.get("sources", {}).get("greenhouse_lever", {})
    if not cfg.get("enabled"):
        return []
    jobs: list[Job] = []
    for slug in cfg.get("greenhouse_companies", []):
        jobs.extend(fetch_greenhouse(slug))
    for slug in cfg.get("lever_companies", []):
        jobs.extend(fetch_lever(slug))
    return jobs
