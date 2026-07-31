"""Resume tailoring + cover letter generation via the Anthropic (Claude) API.

Given a job description and the structured resume_profile.yaml, asks Claude to:
  1. Pick/rewrite the most relevant summary + bullet points for THIS job (never invents
     experience that isn't in the profile — it only re-emphasizes and rephrases).
  2. Write a short, specific cover letter referencing the actual job and company.

Both outputs are returned as plain text/markdown that the apply-engine can drop into
resume/cover-letter fields or render to PDF.
"""
from __future__ import annotations

import json
from dataclasses import dataclass

from anthropic import Anthropic

from .config import get_settings, load_resume_profile

MODEL = "claude-sonnet-4-5"

TAILOR_SYSTEM_PROMPT = """You are a careful, honest resume/cover-letter assistant.
You are given a candidate's structured resume profile (ground truth — never invent facts
outside of it) and a target job description. Produce:

1. `tailored_summary`: a 3-4 sentence professional summary reordered/reworded to foreground
   the skills and experience most relevant to this specific job. Same facts as the profile,
   different emphasis.
2. `tailored_bullets`: for each existing experience entry, 3-6 of its bullets, lightly
   reworded for relevance and keyword alignment with the JD, but never fabricated.
3. `cover_letter`: a concise (250-350 word) cover letter addressed generically (\"Hiring Team\")
   referencing the actual company name and 2-3 concrete specifics from the JD, tying them to
   2-3 concrete specifics from the candidate's real background. No generic filler.
4. `unclear_fields`: a list of short questions ONLY if the JD implies an application question
   you cannot answer confidently from the profile (e.g. \"expected salary\", \"notice period\",
   \"visa sponsorship needed?\", \"why this company specifically\"). Empty list if none.

Return strict JSON with exactly these four keys. Do not fabricate metrics, dates, employers,
titles, or skills that are not present in the profile."""


@dataclass
class TailorResult:
    tailored_summary: str
    tailored_bullets: dict
    cover_letter: str
    unclear_fields: list[str]


def tailor_for_job(job_title: str, company: str, job_description: str) -> TailorResult:
    settings = get_settings()
    profile = load_resume_profile()
    client = Anthropic(api_key=settings.anthropic_api_key)

    user_content = f"""RESUME PROFILE (ground truth JSON):
{json.dumps(profile, ensure_ascii=False, indent=2)}

JOB TITLE: {job_title}
COMPANY: {company}
JOB DESCRIPTION:
{job_description}

Return only the JSON object described in your instructions, no other text."""

    resp = client.messages.create(
        model=MODEL,
        max_tokens=2000,
        system=TAILOR_SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_content}],
    )
    text = "".join(block.text for block in resp.content if block.type == "text")
    # Claude sometimes wraps JSON in ```json fences despite instructions — strip defensively.
    text = text.strip()
    if text.startswith("```"):
        text = text.split("```")[1]
        if text.startswith("json"):
            text = text[4:]
    data = json.loads(text)
    return TailorResult(
        tailored_summary=data.get("tailored_summary", ""),
        tailored_bullets=data.get("tailored_bullets", {}),
        cover_letter=data.get("cover_letter", ""),
        unclear_fields=data.get("unclear_fields", []),
    )
