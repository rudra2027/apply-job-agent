"""WhatsApp Cloud API (Meta) integration.

Two directions:
  - OUTBOUND: send_job_alert() sends an interactive message with "Apply" / "Skip" buttons.
              send_question() sends a plain text question (used for unclear form fields
              and for relaying OTP/2FA challenges from the high-risk site logins).
  - INBOUND:  the FastAPI webhook in app.py calls handle_incoming() with whatever the user
              taps or types back. This module just does the HTTP calls; app.py wires the
              webhook route and dispatches replies to the orchestrator's pending-confirmation
              store.

Setup (free tier, no business verification needed for personal/dev use):
  1. developers.facebook.com -> create a new App -> add the "WhatsApp" product.
  2. Meta gives you a test phone number + up to 5 verified recipient numbers for free.
     Add your own WhatsApp number (+91 95892 11541) as a verified recipient in the
     WhatsApp > API Setup screen (you'll get an SMS/WhatsApp code to confirm it's yours).
  3. Copy the temporary access token + phone number ID shown there into your .env
     (WHATSAPP_ACCESS_TOKEN, WHATSAPP_PHONE_NUMBER_ID). The temp token expires in 24h;
     under App settings > WhatsApp > Configuration you can generate a longer-lived
     System User token once you're past initial testing.
  4. Set WHATSAPP_VERIFY_TOKEN to any random string you pick, and use that same string
     when Meta asks you to verify your webhook URL (Configuration > Webhook).
  5. Your webhook URL is https://<your-render-app>.onrender.com/webhook — see README.
"""
from __future__ import annotations

import httpx

from .config import get_settings

GRAPH_API_BASE = "https://graph.facebook.com/v20.0"


def _url() -> str:
    settings = get_settings()
    return f"{GRAPH_API_BASE}/{settings.whatsapp_phone_number_id}/messages"


def _headers() -> dict:
    settings = get_settings()
    return {
        "Authorization": f"Bearer {settings.whatsapp_access_token}",
        "Content-Type": "application/json",
    }


def send_outreach_alert(
    job_id: str, title: str, company: str, location: str, source: str, job_url: str,
    contact_email: str | None, contact_confidence: int, contact_source: str,
) -> None:
    """Interactive message with Send / Skip buttons for a direct HR/recruiter email outreach.
    job_id must be <=256 bytes, used as the button's callback id so the webhook knows which
    job you responded to."""
    settings = get_settings()

    if not contact_email:
        contact_line = "⚠️ No contact email found for this company — can't send automatically."
    elif contact_source == "hunter":
        contact_line = f"To: {contact_email} (Hunter.io, {contact_confidence}% confidence)"
    else:
        contact_line = f"To: {contact_email} (⚠️ unverified guess, not a confirmed person)"

    body_text = (
        f"*{title}* @ *{company}*\n"
        f"{location} · via {source}\n"
        f"{job_url}\n"
        f"{contact_line}\n\n"
        f"Tailored resume + cover letter are ready. Send this outreach email?"
    )
    payload = {
        "messaging_product": "whatsapp",
        "to": settings.whatsapp_recipient_number,
        "type": "interactive",
        "interactive": {
            "type": "button",
            "body": {"text": body_text},
            "action": {
                "buttons": [
                    {"type": "reply", "reply": {"id": f"send:{job_id}", "title": "Send"}},
                    {"type": "reply", "reply": {"id": f"skip:{job_id}", "title": "Skip"}},
                ]
            },
        },
    }
    _post(payload)


def send_question(text: str) -> None:
    """Plain text message — used for unclear application fields and OTP relay.
    Reply is picked up as free text by the webhook."""
    settings = get_settings()
    payload = {
        "messaging_product": "whatsapp",
        "to": settings.whatsapp_recipient_number,
        "type": "text",
        "text": {"body": text},
    }
    _post(payload)


def send_status(text: str) -> None:
    """Fire-and-forget status update (submitted, failed, rate-limited, etc.)."""
    send_question(text)


def _post(payload: dict) -> None:
    resp = httpx.post(_url(), headers=_headers(), json=payload, timeout=15)
    resp.raise_for_status()


def verify_webhook(mode: str, token: str, challenge: str) -> str | None:
    """Meta's webhook verification handshake (GET /webhook?hub.mode=subscribe&...)."""
    settings = get_settings()
    if mode == "subscribe" and token == settings.whatsapp_verify_token:
        return challenge
    return None


def parse_incoming(body: dict) -> dict | None:
    """Extract a normalized event from a WhatsApp webhook POST body.
    Returns e.g. {"type": "button", "id": "apply:job123"} or {"type": "text", "text": "35 days"}.
    """
    try:
        entry = body["entry"][0]
        change = entry["changes"][0]["value"]
        messages = change.get("messages")
        if not messages:
            return None
        msg = messages[0]
        if msg["type"] == "interactive" and msg["interactive"]["type"] == "button_reply":
            return {"type": "button", "id": msg["interactive"]["button_reply"]["id"]}
        if msg["type"] == "text":
            return {"type": "text", "text": msg["text"]["body"]}
        return None
    except (KeyError, IndexError):
        return None
