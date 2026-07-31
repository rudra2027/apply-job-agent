"""Shared Playwright helpers for the high-ban-risk, login-required sources
(LinkedIn, Naukri, Instahyre, Hirist).

READ THIS BEFORE RELYING ON linkedin.py / naukri.py / instahyre.py / hirist.py:

These four sites explicitly prohibit automated access in their terms and run active
anti-bot systems (device fingerprinting, behavioral analysis, CAPTCHAs, login-from-new-
location challenges). Concretely, expect:
  - CSS selectors here WILL drift as the sites redesign; treat them as a starting point,
    not a guarantee. Re-check with browser devtools if a step silently does nothing.
  - Logging in headless, from a new IP (e.g. a Render server), very likely triggers an
    OTP/"verify it's you" challenge on first run. That challenge is relayed to you over
    WhatsApp via human_input.ask_and_wait() — reply with the code you receive by SMS/email.
  - A CAPTCHA can appear that this scaffold cannot solve programmatically (and deliberately
    doesn't try to — bypassing CAPTCHAs is something you'd need to do by hand). If one
    blocks the flow, apply() will message you over WhatsApp and skip that job rather than
    getting stuck.
  - Sustained automated use is what gets accounts flagged/suspended. There is no code fix
    for that risk — it's inherent to automating these specific platforms.
"""
from __future__ import annotations

from contextlib import contextmanager

from playwright.sync_api import sync_playwright


@contextmanager
def browser_page(headless: bool = True):
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless)
        context = browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
            ),
            viewport={"width": 1366, "height": 900},
        )
        page = context.new_page()
        try:
            yield page
        finally:
            context.close()
            browser.close()


def safe_fill(page, selector: str, value: str, timeout_ms: int = 5000) -> bool:
    """Fills a field if it exists within the timeout; returns False instead of raising if not
    found, so a single drifted selector doesn't crash the whole apply flow."""
    try:
        page.wait_for_selector(selector, timeout=timeout_ms)
        page.fill(selector, value)
        return True
    except Exception:
        return False


def safe_click(page, selector: str, timeout_ms: int = 5000) -> bool:
    try:
        page.wait_for_selector(selector, timeout=timeout_ms)
        page.click(selector)
        return True
    except Exception:
        return False
