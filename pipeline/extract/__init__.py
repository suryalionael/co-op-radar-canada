"""Rule-based extractors. Every extracted field keeps the text it came from in `evidence`."""

from __future__ import annotations

import datetime as dt
from typing import Any

from pipeline.extract.disclosures import extract_disclosures
from pipeline.extract.duration import extract_duration
from pipeline.extract.pay import extract_pay
from pipeline.extract.province import extract_location
from pipeline.extract.role_type import extract_role_type
from pipeline.extract.skills import extract_skills
from pipeline.extract.term import extract_term
from pipeline.extract.track import extract_track
from pipeline.extract.work_auth import extract_work_auth
from pipeline.models import RawPosting
from pipeline.sources import job_fields
from pipeline.text import html_to_text

CONTEXT_CHARS = 70


def quote_context(span: str, *texts: str, width: int = CONTEXT_CHARS) -> str | None:
    """A short quote around the first place `span` appears, cut at word boundaries.

    Used to show the posting's own words next to an extracted fact. Ellipses mark
    where the quote was cut.
    """
    for text in texts:
        at = text.find(span)
        if at < 0:
            continue
        start, end = max(0, at - width), min(len(text), at + len(span) + width)
        if start > 0:
            space = text.find(" ", start, at)
            start = space + 1 if space >= 0 else start
        if end < len(text):
            space = text.rfind(" ", at + len(span), end)
            end = space if space >= 0 else end
        quote = " ".join(text[start:end].split())
        return ("…" if start > 0 else "") + quote + ("…" if end < len(text) else "")
    return None


def extract_posting(raw: RawPosting, description_html: str, reference: dt.date | None = None) -> dict[str, Any]:
    """Every extracted Posting field for one raw posting.

    `reference` is the day the posting was last seen open; a season with no year is read as the next one after it.
    """
    description = html_to_text(description_html)
    job = job_fields(raw)
    evidence: dict[str, str] = {}

    term = extract_term(raw.title, description, reference)
    if term.evidence:
        evidence["term"] = term.evidence
    if term.dates_evidence:
        evidence["term_dates"] = term.dates_evidence
    if term.ambiguous:
        evidence["term_ambiguous"] = " | ".join(term.ambiguous)

    duration = extract_duration(raw.title, description, term.start, term.end, term.dates_evidence)
    if duration.evidence:
        evidence["duration"] = duration.evidence

    location = extract_location(raw.location_raw, raw.workplace_hint)
    if location.province_evidence:
        evidence["province"] = location.province_evidence
    if location.remote_evidence:
        evidence["remote"] = location.remote_evidence

    # The posting's own words around the term and duration, for the site's evidence quotes.
    for field in ("term", "duration"):
        span = evidence.get(field, "").split(" | ")[0]
        context = quote_context(span, raw.title, description) if span else None
        if context:
            evidence[f"{field}_context"] = context

    track, track_evidence = extract_track(raw.title, description)
    if track_evidence:
        evidence["track"] = track_evidence

    role = extract_role_type(raw.title, description, job.employment_type_raw)
    if role.evidence and role.field:
        evidence["is_student_role"] = role.evidence  # the exact span
        evidence["role_type_field"] = role.field  # employment_type, title or description

    pay = extract_pay(description)
    if pay:
        evidence["pay"] = pay.evidence
        evidence["pay_context"] = quote_context(pay.evidence, description) or pay.evidence
    work_auth, work_auth_evidence = extract_work_auth(description)
    if work_auth_evidence:
        evidence["work_auth"] = work_auth_evidence
    disclosures = extract_disclosures(description)
    if disclosures.vacancy_evidence:
        evidence["vacancy"] = disclosures.vacancy_evidence
    if disclosures.ai_evidence:
        evidence["ai_screening"] = disclosures.ai_evidence

    return {
        "in_canada": location.in_canada,
        "province": location.province,
        "provinces": location.provinces,
        "remote": location.remote,
        "term": term.term,
        "terms": term.terms,
        "term_status": term.status,
        "term_start": term.start,
        "term_end": term.end,
        "term_year": term.year,
        "duration_options_months": duration.options_months,
        "duration_is_range": duration.is_range,
        "duration_status": duration.status,
        "track": track,
        "is_student_role": role.is_student_role,
        "role_type": role.role_type,
        "evidence": evidence,
        "employment_type_raw": job.employment_type_raw,
        "department": job.department,
        "team": job.team,
        "workplace_type_raw": job.workplace_type_raw,
        "posted_on": job.posted_on,
        "pay_min": pay.min if pay else None,
        "pay_max": pay.max if pay else None,
        "pay_period": pay.period if pay else None,
        "pay_currency": pay.currency if pay else None,
        "work_auth": work_auth,
        "existing_vacancy": disclosures.existing_vacancy,
        "ai_screening": disclosures.ai_screening,
        "skills": extract_skills(raw.title, description, raw.employer_id),
    }
