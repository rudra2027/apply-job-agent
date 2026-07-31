from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Job:
    id: str            # stable dedupe key, e.g. "greenhouse:stripe:1234"
    source: str         # "work_at_a_startup" | "surely_remote" | "greenhouse" | "lever" |
                         # "linkedin" | "naukri" | "instahyre" | "hirist"
    title: str
    company: str
    location: str
    url: str
    description: str
    risk: str = "low"    # "low" | "high" — surfaced in the WhatsApp alert
