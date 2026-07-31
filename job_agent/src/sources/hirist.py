"""Hirist — HIGH BAN RISK, read _playwright_base.py's module docstring first.

Hirist (hirist.tech) is run by the same parent company as Instahyre and shares a broadly
similar recruiter-matching model. Selectors below are a rough starting point only — verify
with devtools against your own logged-in session before trusting this.
"""
from __future__ import annotations

from ..config import get_settings
from ..human_input import ask_and_wait
from ..models import Job
from . import _playwright_base as pw
from .. import whatsapp

DASHBOARD_URL = "https://www.hirist.tech/candidate/opportunities/"


def _login(page) -> bool:
    settings = get_settings()
    page.goto("https://www.hirist.tech/login/", wait_until="domcontentloaded")
    pw.safe_fill(page, "input[name='email']", settings.hirist_email)
    pw.safe_fill(page, "input[name='password']", settings.hirist_password)
    pw.safe_click(page, "button[type='submit']")
    page.wait_for_timeout(3000)

    if page.locator("input[name='otp'], input[name='code']").count() > 0:
        code = ask_and_wait("Hirist is asking for a verification code. Reply with the code.")
        if not code:
            whatsapp.send_status("Hirist login: no code received in time, skipping this scan.")
            return False
        pw.safe_fill(page, "input[name='otp'], input[name='code']", code)
        pw.safe_click(page, "button:has-text('Verify')")
        page.wait_for_timeout(2000)
    return True


def scan(preferences: dict) -> list[Job]:
    cfg = preferences.get("sources", {}).get("hirist", {})
    if not cfg.get("enabled"):
        return []
    jobs: list[Job] = []
    with pw.browser_page(headless=True) as page:
        if not _login(page):
            return []
        page.goto(DASHBOARD_URL, wait_until="domcontentloaded")
        page.wait_for_timeout(2000)
        cards = page.locator("div.opportunity, div.job-card").all()
        for card in cards[:20]:
            try:
                title = card.locator("h3, .role-title").inner_text().strip()
                company = card.locator(".company-name, h4").inner_text().strip()
                location = card.locator(".location").inner_text().strip()
                link = card.locator("a").first.get_attribute("href")
            except Exception:
                continue
            if not title or not link:
                continue
            full_url = link if link.startswith("http") else f"https://www.hirist.tech{link}"
            jobs.append(
                Job(
                    id=f"hirist:{full_url.split('?')[0]}",
                    source="hirist",
                    title=title,
                    company=company,
                    location=location or "Unknown",
                    url=full_url,
                    description="",
                    risk="high",
                )
            )
    return jobs


def fetch_description(job: Job) -> str:
    with pw.browser_page(headless=True) as page:
        page.goto(job.url, wait_until="domcontentloaded")
        page.wait_for_timeout(1500)
        try:
            return page.locator(".job-description, .description").inner_text()
        except Exception:
            return ""


def apply(job: Job, tailored_summary: str, cover_letter: str) -> bool:
    with pw.browser_page(headless=True) as page:
        if not _login(page):
            return False
        page.goto(job.url, wait_until="domcontentloaded")
        if pw.safe_click(page, "button:has-text('I am interested'), button:has-text('Apply')", timeout_ms=8000):
            whatsapp.send_status(f"Marked interested / applied: {job.title} @ {job.company} (Hirist).")
            return True
        whatsapp.send_status(f"Couldn't find an apply/interest action for {job.title} @ {job.company} on Hirist (selector likely needs updating). Not submitted.")
        return False
