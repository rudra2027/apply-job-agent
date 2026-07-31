"""Renders the tailored resume (base profile + per-job tailored summary/bullets) to an
actual PDF file, so the email outreach has a real attachment rather than plain text.

Uses ReportLab (pure Python, no system libraries needed — unlike WeasyPrint/wkhtmltopdf,
which need native Pango/Cairo/Qt libs that are a pain to get working reliably on a free
Docker host). Output is a clean, single-column, ATS-readable layout — no tables/columns
that resume-parsing bots choke on.
"""
from __future__ import annotations

from pathlib import Path

from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

from .config import load_resume_profile

_styles = getSampleStyleSheet()
_NAME = ParagraphStyle("Name", parent=_styles["Title"], fontSize=18, spaceAfter=2)
_HEADLINE = ParagraphStyle("Headline", parent=_styles["Normal"], fontSize=10, textColor="#333333", spaceAfter=8)
_CONTACT = ParagraphStyle("Contact", parent=_styles["Normal"], fontSize=9, spaceAfter=12)
_SECTION = ParagraphStyle("Section", parent=_styles["Heading2"], fontSize=12, spaceBefore=12, spaceAfter=4)
_BODY = ParagraphStyle("Body", parent=_styles["Normal"], fontSize=10, spaceAfter=6, leading=14)
_BULLET = ParagraphStyle("Bullet", parent=_styles["Normal"], fontSize=10, leftIndent=14, spaceAfter=3, leading=13)
_JOB_TITLE = ParagraphStyle("JobTitle", parent=_styles["Normal"], fontSize=10.5, spaceBefore=8, spaceAfter=2)


def render_tailored_resume_pdf(
    tailored_summary: str,
    tailored_bullets: dict,
    output_path: str | Path,
) -> Path:
    profile = load_resume_profile()
    personal = profile["personal"]
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    doc = SimpleDocTemplate(
        str(output_path), pagesize=letter,
        leftMargin=0.75 * inch, rightMargin=0.75 * inch,
        topMargin=0.6 * inch, bottomMargin=0.6 * inch,
    )
    story = []

    story.append(Paragraph(personal["full_name"], _NAME))
    story.append(Paragraph(personal["headline"], _HEADLINE))
    contact_line = " | ".join(
        filter(None, [personal.get("phone"), personal.get("email"), personal.get("location"),
                      personal.get("linkedin"), personal.get("github")])
    )
    story.append(Paragraph(contact_line, _CONTACT))

    story.append(Paragraph("SUMMARY", _SECTION))
    story.append(Paragraph(tailored_summary or profile.get("summary", ""), _BODY))

    story.append(Paragraph("EXPERIENCE", _SECTION))
    for exp in profile.get("experience", []):
        story.append(Paragraph(f"<b>{exp['title']}</b> — {exp['company']} <i>({exp['dates']})</i>", _JOB_TITLE))
        bullets = tailored_bullets.get(exp["company"]) or tailored_bullets.get(exp["title"]) or exp.get("bullets", [])
        for b in bullets:
            story.append(Paragraph(f"• {b}", _BULLET))

    story.append(Paragraph("SKILLS", _SECTION))
    for group, items in profile.get("skills", {}).items():
        label = group.replace("_", " ").title()
        story.append(Paragraph(f"<b>{label}:</b> {', '.join(items)}", _BODY))

    story.append(Paragraph("EDUCATION", _SECTION))
    for edu in profile.get("education", []):
        story.append(Paragraph(f"{edu['degree']} <i>({edu['dates']})</i>", _BODY))

    doc.build(story)
    return output_path
