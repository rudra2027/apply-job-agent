"""Tiny SQLite-backed "have we already notified about this job" store.

Without this, a 3-minute scan interval would re-alert you about the same posting roughly
20x/hour until it's applied to or falls out of the search results.
"""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path

from .config import get_settings


def _db_path() -> Path:
    path = Path(get_settings().database_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


@contextmanager
def _conn():
    conn = sqlite3.connect(_db_path())
    try:
        conn.execute(
            """CREATE TABLE IF NOT EXISTS seen_jobs (
                job_id TEXT PRIMARY KEY,
                company TEXT,
                status TEXT DEFAULT 'notified',
                first_seen_at TEXT DEFAULT CURRENT_TIMESTAMP
            )"""
        )
        yield conn
        conn.commit()
    finally:
        conn.close()


def already_seen(job_id: str) -> bool:
    with _conn() as conn:
        row = conn.execute("SELECT 1 FROM seen_jobs WHERE job_id = ?", (job_id,)).fetchone()
        return row is not None


def mark_seen(job_id: str, company: str, status: str = "notified") -> None:
    with _conn() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO seen_jobs (job_id, company, status) VALUES (?, ?, ?)",
            (job_id, company, status),
        )


def already_applied_to_company(company: str) -> bool:
    with _conn() as conn:
        row = conn.execute(
            "SELECT 1 FROM seen_jobs WHERE company = ? AND status = 'applied'", (company,)
        ).fetchone()
        return row is not None


def update_status(job_id: str, status: str) -> None:
    with _conn() as conn:
        conn.execute("UPDATE seen_jobs SET status = ? WHERE job_id = ?", (status, job_id))
