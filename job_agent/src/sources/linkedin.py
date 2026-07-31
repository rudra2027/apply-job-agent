"""LinkedIn — HIGH BAN RISK, read _playwright_base.py's module docstring first.

LinkedIn's User Agreement (Section 8.2) explicitly prohibits "crawlers, bots... that scrape
or automate activity" on the platform, and actively suspends accounts for it. You've chosen
to proceed anyway (auto-fill + auto-submit, gated on your WhatsApp confirmation per job).

This targets "Easy Apply" postings only — multi-page external-site applications aren't
handled here (LinkedIn redirects those off-platform, at which point this module can't help).
"""
from __future__ import annotations

from ..config import get_settings
from ..human_input import ask_and_wait
from ..models import Job
from . import _playwright_base as pw
from .. import whatsapp

SEARCH_URL = "https://www.linkedin.com/jobs/search/?keywords={query}&f_AL=true&f_WT=2%2C3"
ROLE_QUERIES = ["DevOps Engineer", "Site Reliability Engineer", "Platform Engineer", "MLOps Engineer", "Forward Deployed Engineer"]


def _login(page) -> bool:
    settings = get_settings()
    page.goto("https://www.linkedin.com/login", wait_until="domcontentloaded")
    pw.safe_fill(page, "#username", settings.linkedin_email)
    pw.safe_fill(page, "#password", settings.linkedin_password)
    pw.safe_click(page, "button[type='submit']")
    page.wait_for_timeout(3000)

    if "checkpoint" in page.url or page.locator("input[name='pin']").count() > 0:
        code = ask_and_wait(
            "LinkedIn is asking for a verification code (sent to your email/phone). Reply with the code."
        )
        if not code:
            whatsapp.send_status("LinkedIn login: no verification code received in time, skipping this scan.")
            return False
        pw.safe_fill(page, "input[name='pin']", code)
        pw.safe_click(page, "button#submit")
        page.wait_for_timeout(3000)

    if "feed" not in page.url and "checkpoint" in page.url:
        whatsapp.send_status("LinkedIn login hit a challenge this scaffold can't clear automatically (likely a CAPTCHA). Skipping.")
        return False
    return True


def scan(preferences: dict) -> list[Job]:
    cfg = preferences.get("sources", {}).get("linkedin", {})
    if not cfg.get("enabled"):
        return []
    jobs: list[Job] = []
    with pw.browser_page(headless=True) as page:
        if not _login(page):
            return []
        for query in ROLE_QUERIES:
            page.goto(SEARCH_URL.format(query=query.replace(" ", "%20")), wait_until="domcontentloaded")
            page.wait_for_timeout(2000)
            cards = page.locator("ul.jobs-search__results-list li").all()
            for card in cards[:15]:
                try:
                    title = card.locator("h3").inner_text().strip()
                    company = card.locator("h4").inner_text().strip()
                    location = card.locator(".job-search-card__location").inner_text().strip()
                    link = card.locator("a").first.get_attribute("href")
                except Exception:
                    continue
                if not title or not link:
                    continue
                jobs.append(
                    Job(
                        id=f"linkedin:{link.split('?')[0]}",
                        source="linkedin",
                        title=title,
                        company=company,
                        location=location,
                        url=link,
                        description="",  # fetched lazily in apply() to avoid extra page loads during scan
                        risk="high",
                    )
                )
    return jobs


def fetch_description(job: Job) -> str:
    with pw.browser_page(headless=True) as page:
        page.goto(job.url, wait_until="domcontentloaded")
        page.wait_for_timeout(1500)
        try:
            return page.locator(".jobs-description__content").inner_text()
        except Exception:
            return ""


def apply(job: Job, tailored_summary: str, cover_letter: str) -> bool:
    """Attempts LinkedIn Easy Apply. Returns True on submitted, False otherwise (and messages
    you over WhatsApp explaining why)."""
    with pw.browser_page(headless=True) as page:
        if not _login(page):
            return False
        page.goto(job.url, wait_until="domcontentloaded")
        if not pw.safe_click(page, "button.jobs-apply-button", timeout_ms=8000):
            whatsapp.send_status(f"Couldn't find an Easy Apply button for {job.title} @ {job.company} — likely redirects off-platform. Skipped.")
            return False

        # LinkedIn's Easy Apply is a multi-step wizard with variable custom questions.
        # Walk "Next"/"Review" until a "Submit application" button appears; for any text
        # input we can't confidently fill, ask you over WhatsApp rather than guessing.
        for _ in range(8):
            unknown_inputs = page.locator("input[type='text']:not([value])").all()
            for inp in unknown_inputs[:3]:
                label = ""
                try:
                    label = inp.locator("xpath=ancestor::label[1]").inner_text()
                except Exception:
                    pass
                if label:
                    answer = ask_and_wait(f"LinkedIn application for {job.title} @ {job.company} asks: \"{label}\". Your answer?")
                    if answer:
                        inp.fill(answer)

            if pw.safe_click(page, "button[aria-label='Submit application']", timeout_ms=3000):
                whatsapp.send_status(f"Submitted: {job.title} @ {job.company} (LinkedIn).")
                return True
            if not pw.safe_click(page, "button[aria-label='Continue to next step']", timeout_ms=3000):
                if not pw.safe_click(page, "button[aria-label='Review your application']", timeout_ms=3000):
                    break
        whatsapp.send_status(f"Got stuck partway through LinkedIn's apply flow for {job.title} @ {job.company} (selectors likely need updating). Not submitted.")
        return False
