"""Naukri.com — HIGH BAN RISK, read _playwright_base.py's module docstring first.

Naukri runs active anti-bot/rate-limit detection. Selectors below are a best-effort
starting point based on Naukri's general layout as of writing — verify with devtools
before relying on this, since job boards redesign frequently and this scaffold cannot be
tested against a live Naukri session from this environment.
"""
from __future__ import annotations

from ..config import get_settings
from ..human_input import ask_and_wait
from ..models import Job
from . import _playwright_base as pw
from .. import whatsapp

SEARCH_URL = "https://www.naukri.com/{query}-jobs"
ROLE_QUERIES = ["devops-engineer", "site-reliability-engineer", "platform-engineer", "mlops-engineer"]


def _login(page) -> bool:
    settings = get_settings()
    page.goto("https://www.naukri.com/nlogin/login", wait_until="domcontentloaded")
    pw.safe_fill(page, "#usernameField", settings.naukri_email)
    pw.safe_fill(page, "#passwordField", settings.naukri_password)
    pw.safe_click(page, "button[type='submit']")
    page.wait_for_timeout(3000)

    if page.locator("input[name='otp']").count() > 0:
        code = ask_and_wait("Naukri is asking for an OTP (sent to your email/phone). Reply with the code.")
        if not code:
            whatsapp.send_status("Naukri login: no OTP received in time, skipping this scan.")
            return False
        pw.safe_fill(page, "input[name='otp']", code)
        pw.safe_click(page, "button#verifyOtp")
        page.wait_for_timeout(2000)

    if page.locator("text=captcha").count() > 0:
        whatsapp.send_status("Naukri showed a CAPTCHA this scaffold can't clear automatically. Skipping.")
        return False
    return True


def scan(preferences: dict) -> list[Job]:
    cfg = preferences.get("sources", {}).get("naukri", {})
    if not cfg.get("enabled"):
        return []
    jobs: list[Job] = []
    with pw.browser_page(headless=True) as page:
        if not _login(page):
            return []
        for query in ROLE_QUERIES:
            page.goto(SEARCH_URL.format(query=query), wait_until="domcontentloaded")
            page.wait_for_timeout(2000)
            cards = page.locator("article.jobTuple, div.cust-job-tuple").all()
            for card in cards[:15]:
                try:
                    title = card.locator("a.title, a.title.ellipsis").inner_text().strip()
                    company = card.locator("a.subTitle, a.comp-name").inner_text().strip()
                    location = card.locator(".locWdth, .loc-wrap").inner_text().strip()
                    link = card.locator("a.title, a.title.ellipsis").first.get_attribute("href")
                except Exception:
                    continue
                if not title or not link:
                    continue
                jobs.append(
                    Job(
                        id=f"naukri:{link.split('?')[0]}",
                        source="naukri",
                        title=title,
                        company=company,
                        location=location,
                        url=link,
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
            return page.locator(".dang-inner-html, .job-desc").inner_text()
        except Exception:
            return ""


def apply(job: Job, tailored_summary: str, cover_letter: str) -> bool:
    with pw.browser_page(headless=True) as page:
        if not _login(page):
            return False
        page.goto(job.url, wait_until="domcontentloaded")
        if not pw.safe_click(page, "#apply-button, button.apply-button", timeout_ms=8000):
            whatsapp.send_status(f"Couldn't find an Apply button for {job.title} @ {job.company} on Naukri. Skipped.")
            return False

        for _ in range(6):
            questions = page.locator("textarea, input[type='text']").all()
            for q in questions[:3]:
                label = ""
                try:
                    label = q.locator("xpath=preceding::label[1]").inner_text()
                except Exception:
                    pass
                if label and not (q.input_value() if q.get_attribute("type") == "text" else q.inner_text()):
                    answer = ask_and_wait(f"Naukri application for {job.title} @ {job.company} asks: \"{label}\". Your answer?")
                    if answer:
                        q.fill(answer)

            if pw.safe_click(page, "button:has-text('Submit')", timeout_ms=3000):
                whatsapp.send_status(f"Submitted: {job.title} @ {job.company} (Naukri).")
                return True
            if not pw.safe_click(page, "button:has-text('Save and continue'), button:has-text('Next')", timeout_ms=3000):
                break
        whatsapp.send_status(f"Got stuck partway through Naukri's apply flow for {job.title} @ {job.company} (selectors likely need updating). Not submitted.")
        return False
