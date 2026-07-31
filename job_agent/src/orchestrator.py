"""Ties everything together: scan low-risk sources -> dedupe -> tailor -> find an HR/
recruiter contact -> render a tailored resume PDF -> WhatsApp Send/Skip preview -> on your
"Send" tap, email the contact directly with the cover letter as the body and the resume
attached.

LinkedIn/Naukri/Instahyre/Hirist have been removed from this pipeline (see
config/preferences.yaml) — their modules still exist in src/sources/ for reference but are
no longer imported here.

app.py calls run_scan_cycle() on a schedule, and routes incoming WhatsApp webhook events to
handle_whatsapp_event().
"""
from __future__ import annotations

import logging
import threading
from pathlib import Path

from . import contacts, dedupe, email_sender, human_input, resume_pdf, whatsapp
from .config import load_preferences, load_resume_profile
from .models import Job
from .sources import greenhouse_lever, surely_remote, work_at_a_startup
from .tailor import tailor_for_job

logger = logging.getLogger("orchestrator")

FETCH_DESCRIPTION_MODULES = {
    "greenhouse": greenhouse_lever,
    "lever": greenhouse_lever,
    "work_at_a_startup": work_at_a_startup,
    "surely_remote": surely_remote,
}

RESUME_TMP_DIR = Path("./data/resumes")

# job_id -> {"job": Job, "cover_letter": str, "resume_pdf_path": Path, "contact_email": str}
_pending_jobs: dict[str, dict] = {}
_pending_lock = threading.Lock()


def _scan_all_sources(preferences: dict) -> list[Job]:
    jobs: list[Job] = []
    jobs.extend(greenhouse_lever.scan(preferences))
    jobs.extend(work_at_a_startup.scan(preferences))
    jobs.extend(surely_remote.scan(preferences))
    return jobs


def _title_blacklisted(title: str, preferences: dict) -> bool:
    blacklist = [t.lower() for t in preferences.get("title_blacklist", [])]
    return any(b in title.lower() for b in blacklist)


def run_scan_cycle() -> None:
    preferences = load_preferences()
    outreach_cfg = preferences.get("sources", {}).get("email_outreach", {})
    jobs = _scan_all_sources(preferences)
    logger.info("scan cycle found %d candidate jobs across all sources", len(jobs))

    for job in jobs:
        if dedupe.already_seen(job.id):
            continue
        if _title_blacklisted(job.title, preferences):
            dedupe.mark_seen(job.id, job.company, status="blacklisted")
            continue
        if preferences.get("apply_once_per_company") and dedupe.already_applied_to_company(job.company):
            dedupe.mark_seen(job.id, job.company, status="skipped_dupe_company")
            continue

        description = job.description
        if not description and job.source in FETCH_DESCRIPTION_MODULES:
            fetch_fn = getattr(FETCH_DESCRIPTION_MODULES[job.source], "fetch_description", None)
            if fetch_fn:
                try:
                    description = fetch_fn(job)
                except Exception:
                    logger.exception("fetch_description failed for %s", job.id)

        try:
            result = tailor_for_job(job.title, job.company, description or job.title)
        except Exception:
            logger.exception("tailoring failed for %s — skipping", job.id)
            dedupe.mark_seen(job.id, job.company, status="tailor_failed")
            continue

        contact = None
        if outreach_cfg.get("enabled", True):
            try:
                contact = contacts.find_contact(job)
            except Exception:
                logger.exception("contact lookup failed for %s", job.id)

        resume_path = RESUME_TMP_DIR / f"{job.id.replace(':', '_').replace('/', '_')}.pdf"
        try:
            resume_pdf.render_tailored_resume_pdf(result.tailored_summary, result.tailored_bullets, resume_path)
        except Exception:
            logger.exception("resume PDF render failed for %s", job.id)
            dedupe.mark_seen(job.id, job.company, status="pdf_failed")
            continue

        with _pending_lock:
            _pending_jobs[job.id] = {
                "job": job,
                "cover_letter": result.cover_letter,
                "resume_pdf_path": resume_path,
                "contact_email": contact.email if contact else None,
            }

        whatsapp.send_outreach_alert(
            job_id=job.id,
            title=job.title,
            company=job.company,
            location=job.location,
            source=job.source,
            job_url=job.url,
            contact_email=contact.email if contact else None,
            contact_confidence=contact.confidence if contact else 0,
            contact_source=contact.source if contact else "none",
        )
        dedupe.mark_seen(job.id, job.company, status="notified")

        if result.unclear_fields:
            questions = "; ".join(result.unclear_fields)
            whatsapp.send_question(
                f"For {job.title} @ {job.company}, you may want to address in the cover letter: {questions}. "
                f"Reply now if you want me to fold in an answer before you tap Send."
            )


def handle_whatsapp_event(event: dict) -> None:
    """Called by app.py's webhook route for every parsed inbound WhatsApp message."""
    if event["type"] == "text":
        if human_input.has_pending():
            human_input.resolve_latest(event["text"])
        return

    if event["type"] != "button":
        return

    action, _, job_id = event["id"].partition(":")
    with _pending_lock:
        pending = _pending_jobs.get(job_id)

    if not pending:
        whatsapp.send_status("That job listing has expired or already been handled.")
        return

    if action == "skip":
        dedupe.update_status(job_id, "skipped_by_user")
        with _pending_lock:
            _pending_jobs.pop(job_id, None)
        return

    if action == "send":
        job: Job = pending["job"]
        contact_email = pending["contact_email"]
        if not contact_email:
            whatsapp.send_status(f"No contact email on file for {job.company} — reply with an email address to send to, or skip this one.")
            return

        def _run_send():
            try:
                profile = load_resume_profile()
                preferences = load_preferences()
                subject = preferences.get("sources", {}).get("email_outreach", {}).get(
                    "subject_template", "{role} — {your_name}"
                ).format(role=job.title, your_name=profile["personal"]["full_name"])
                email_sender.send_application_email(
                    to_email=contact_email,
                    subject=subject,
                    cover_letter_body=pending["cover_letter"],
                    resume_pdf_path=pending["resume_pdf_path"],
                    applicant_name=profile["personal"]["full_name"],
                )
                dedupe.update_status(job_id, "applied")
                whatsapp.send_status(f"Sent: {job.title} @ {job.company} -> {contact_email}")
            except Exception:
                logger.exception("email send failed for %s", job_id)
                dedupe.update_status(job_id, "send_failed")
                whatsapp.send_status(f"Failed to send the outreach email for {job.title} @ {job.company} — check logs.")
            finally:
                with _pending_lock:
                    _pending_jobs.pop(job_id, None)

        # Off the webhook's response thread — SMTP + PDF I/O shouldn't block it.
        threading.Thread(target=_run_send, daemon=True).start()
        whatsapp.send_status(f"Sending your outreach email for {job.title} @ {job.company} now...")
