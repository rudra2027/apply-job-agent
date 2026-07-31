"""Single persistent process: FastAPI app for the WhatsApp webhook + a background
APScheduler job running the scan cycle every N minutes.

Run locally:   uvicorn app:app --host 0.0.0.0 --port 8000
Deploy (free): see README.md for the Render free-tier web-service setup.
"""
from __future__ import annotations

import logging

from apscheduler.schedulers.background import BackgroundScheduler
from fastapi import FastAPI, Request
from fastapi.responses import PlainTextResponse

from src import whatsapp
from src.config import effective_scan_interval_minutes
from src.orchestrator import handle_whatsapp_event, run_scan_cycle

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("app")

app = FastAPI(title="job-application-agent")
scheduler = BackgroundScheduler()


@app.on_event("startup")
def _startup():
    interval = effective_scan_interval_minutes()
    scheduler.add_job(run_scan_cycle, "interval", minutes=interval, id="scan_cycle", max_instances=1)
    scheduler.start()
    logger.info("Scheduler started: scanning every %d minute(s).", interval)


@app.on_event("shutdown")
def _shutdown():
    scheduler.shutdown(wait=False)


@app.get("/")
def health():
    return {"status": "ok"}


@app.get("/webhook")
def verify(request: Request):
    """Meta's webhook verification handshake."""
    mode = request.query_params.get("hub.mode", "")
    token = request.query_params.get("hub.verify_token", "")
    challenge = request.query_params.get("hub.challenge", "")
    result = whatsapp.verify_webhook(mode, token, challenge)
    if result is None:
        return PlainTextResponse("forbidden", status_code=403)
    return PlainTextResponse(result)


@app.post("/webhook")
async def incoming(request: Request):
    body = await request.json()
    event = whatsapp.parse_incoming(body)
    if event:
        handle_whatsapp_event(event)
    return {"status": "received"}


@app.post("/scan-now")
def scan_now():
    """Manual trigger — handy for testing without waiting for the schedule."""
    run_scan_cycle()
    return {"status": "scan triggered"}
