"""Loads YAML config + environment variables into simple objects the rest of the app uses."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv

load_dotenv()

ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT / "config"


def _load_yaml(name: str) -> dict[str, Any]:
    with open(CONFIG_DIR / name, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


@dataclass
class Settings:
    anthropic_api_key: str = field(default_factory=lambda: os.getenv("ANTHROPIC_API_KEY", ""))

    whatsapp_access_token: str = field(default_factory=lambda: os.getenv("WHATSAPP_ACCESS_TOKEN", ""))
    whatsapp_phone_number_id: str = field(default_factory=lambda: os.getenv("WHATSAPP_PHONE_NUMBER_ID", ""))
    whatsapp_verify_token: str = field(default_factory=lambda: os.getenv("WHATSAPP_VERIFY_TOKEN", ""))
    whatsapp_recipient_number: str = field(default_factory=lambda: os.getenv("WHATSAPP_RECIPIENT_NUMBER", ""))

    # LinkedIn/Naukri/Instahyre/Hirist credentials are no longer used (those sources were
    # removed from the active pipeline) but are left here, defaulting to empty, in case you
    # ever knowingly re-enable one of the modules in src/sources/.
    linkedin_email: str = field(default_factory=lambda: os.getenv("LINKEDIN_EMAIL", ""))
    linkedin_password: str = field(default_factory=lambda: os.getenv("LINKEDIN_PASSWORD", ""))
    naukri_email: str = field(default_factory=lambda: os.getenv("NAUKRI_EMAIL", ""))
    naukri_password: str = field(default_factory=lambda: os.getenv("NAUKRI_PASSWORD", ""))
    instahyre_email: str = field(default_factory=lambda: os.getenv("INSTAHYRE_EMAIL", ""))
    instahyre_password: str = field(default_factory=lambda: os.getenv("INSTAHYRE_PASSWORD", ""))
    hirist_email: str = field(default_factory=lambda: os.getenv("HIRIST_EMAIL", ""))
    hirist_password: str = field(default_factory=lambda: os.getenv("HIRIST_PASSWORD", ""))

    # --- Contact-finding + email outreach (the active apply mechanism now) ---
    hunter_api_key: str = field(default_factory=lambda: os.getenv("HUNTER_API_KEY", ""))
    gmail_address: str = field(default_factory=lambda: os.getenv("GMAIL_ADDRESS", ""))
    gmail_app_password: str = field(default_factory=lambda: os.getenv("GMAIL_APP_PASSWORD", ""))

    scan_interval_minutes: int = field(
        default_factory=lambda: int(os.getenv("SCAN_INTERVAL_MINUTES", "0")) or None
    )
    database_path: str = field(default_factory=lambda: os.getenv("DATABASE_PATH", "./data/seen_jobs.db"))


def load_resume_profile() -> dict[str, Any]:
    return _load_yaml("resume_profile.yaml")


def load_preferences() -> dict[str, Any]:
    return _load_yaml("preferences.yaml")


def get_settings() -> Settings:
    return Settings()


def effective_scan_interval_minutes() -> int:
    """Env var overrides the YAML default; YAML default is what the user explicitly asked for (3)."""
    s = get_settings()
    if s.scan_interval_minutes:
        return s.scan_interval_minutes
    prefs = load_preferences()
    return int(prefs.get("scan_interval_minutes", 30))
