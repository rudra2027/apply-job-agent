"""Sends the outreach email: cover letter as the body, tailored resume PDF attached.

Uses Gmail SMTP with an App Password (works for any Gmail account with 2-Step Verification
enabled — no OAuth app/consent screen needed, simplest free option). See README for the
exact steps to generate one.

Consumer Gmail caps around 500 recipients/day — far more than a personal job search needs,
but noted here so a runaway loop doesn't max you out silently.
"""
from __future__ import annotations

import smtplib
from email.message import EmailMessage
from pathlib import Path

from .config import get_settings

SMTP_HOST = "smtp.gmail.com"
SMTP_PORT = 587


def send_application_email(
    to_email: str,
    subject: str,
    cover_letter_body: str,
    resume_pdf_path: str | Path,
    applicant_name: str,
) -> None:
    settings = get_settings()
    if not settings.gmail_address or not settings.gmail_app_password:
        raise RuntimeError("GMAIL_ADDRESS / GMAIL_APP_PASSWORD not configured — see README.")

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = f"{applicant_name} <{settings.gmail_address}>"
    msg["To"] = to_email
    msg.set_content(cover_letter_body)

    pdf_path = Path(resume_pdf_path)
    msg.add_attachment(
        pdf_path.read_bytes(),
        maintype="application",
        subtype="pdf",
        filename=f"{applicant_name.replace(' ', '_')}_Resume.pdf",
    )

    with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as server:
        server.starttls()
        server.login(settings.gmail_address, settings.gmail_app_password)
        server.send_message(msg)
