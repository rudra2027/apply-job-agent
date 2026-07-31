"""In-process "ask a human over WhatsApp and block until they answer" primitive.

Used for two things:
  1. Unclear application form fields ("expected salary?", "notice period?") surfaced by
     tailor.py's `unclear_fields`.
  2. OTP / 2FA codes challenged by LinkedIn/Naukri/Instahyre/Hirist during automated login.

This is intentionally simple (in-memory, thread-Event based) rather than a message queue —
fine for a single-user, single-process deployment like this one. If you ever run multiple
worker processes, swap this for a Redis-backed wait instead.
"""
from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass

from . import whatsapp

_DEFAULT_TIMEOUT_SECONDS = 15 * 60  # give yourself 15 minutes to reply before the apply attempt aborts


@dataclass
class _PendingRequest:
    event: threading.Event
    answer: str | None = None


_pending: dict[str, _PendingRequest] = {}
_lock = threading.Lock()


def ask_and_wait(question: str, timeout_seconds: int = _DEFAULT_TIMEOUT_SECONDS) -> str | None:
    """Sends `question` over WhatsApp, blocks the calling thread until a text reply arrives
    (via the webhook -> resolve()), or until timeout. Returns None on timeout."""
    request_id = str(uuid.uuid4())[:8]
    pending = _PendingRequest(event=threading.Event())
    with _lock:
        _pending[request_id] = pending

    whatsapp.send_question(f"[{request_id}] {question}")

    got_answer = pending.event.wait(timeout=timeout_seconds)
    with _lock:
        _pending.pop(request_id, None)
    return pending.answer if got_answer else None


def resolve_latest(answer_text: str) -> bool:
    """Called by the webhook handler for any incoming free-text message. Resolves the
    OLDEST still-pending request (simple single-user assumption: you only get asked one
    thing at a time in practice, since apply flows run sequentially)."""
    with _lock:
        if not _pending:
            return False
        request_id = next(iter(_pending))
        pending = _pending[request_id]
        pending.answer = answer_text
        pending.event.set()
        return True


def has_pending() -> bool:
    with _lock:
        return bool(_pending)
