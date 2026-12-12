"""Email alerts: what a subscription is, which postings match it, and the emails we send.

Plain Python with no Azure imports, so all of it is unit-tested (tests/cloud/). The triggers in
function_app.py only move data between HTTP, storage, SQL and email and call into here.

Email law (CASL): nothing is sent before the address confirms; every email names the sender,
links to the project, and carries a one-click unsubscribe link.
"""

from __future__ import annotations

import datetime as dt
import html
import re
import secrets
from dataclasses import asdict, dataclass
from typing import Any

PROVINCES = {
    "ON": "Ontario", "QC": "Quebec", "BC": "British Columbia", "AB": "Alberta", "MB": "Manitoba",
    "SK": "Saskatchewan", "NS": "Nova Scotia", "NB": "New Brunswick", "NL": "Newfoundland and Labrador",
    "PE": "Prince Edward Island", "YT": "Yukon", "NT": "Northwest Territories", "NU": "Nunavut",
}  # fmt: skip
TRACKS = {
    "software": "Software", "data_science": "Data science", "data_analytics": "Data analytics",
    "data_eng": "Data engineering", "ml_ai": "ML / AI", "business_ops": "Business and operations",
    "design": "Design and UX", "hardware": "Hardware and electrical", "other": "Other",
}  # fmt: skip
TERM_PATTERN = re.compile(r"^(Winter|Spring|Summer|Fall) 20\d\d$")
COMPANY_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]{0,99}$")
EMAIL_PATTERN = re.compile(r"^[^@\s<>\"']{1,64}@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+$")

MAX_PER_EMAIL = 20
PENDING_TTL = dt.timedelta(days=7)
RESEND_AFTER = dt.timedelta(hours=1)
SENDER_LINE = "Co-op Radar Canada, a free student project"
PROJECT_URL = "https://github.com/suryalionael/co-op-radar-canada"


class InvalidRequest(ValueError):
    """The request can't be accepted; the message is safe to show the visitor."""


@dataclass(frozen=True)
class Filters:
    """What a subscriber wants. Every field is optional; none set means every new posting."""

    term: str | None = None
    province: str | None = None
    months: int | None = None
    track: str | None = None
    company: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {k: v for k, v in asdict(self).items() if v is not None}


def normalize_email(raw: Any) -> str:
    email = str(raw or "").strip().lower()
    if len(email) > 254 or not EMAIL_PATTERN.match(email):
        raise InvalidRequest("Enter a valid email address.")
    return email


def normalize_filters(raw: Any) -> Filters:
    """Accept only values the site offers; anything else is a bad request, never stored."""
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        raise InvalidRequest("Filters must be an object.")
    term = (str(raw.get("term") or "").strip()) or None
    province = (str(raw.get("province") or "").strip().upper()) or None
    track = (str(raw.get("track") or "").strip()) or None
    company = (str(raw.get("company") or "").strip().lower()) or None
    months_raw = raw.get("months")
    if term and not TERM_PATTERN.match(term):
        raise InvalidRequest("Unknown term.")
    if province and province not in PROVINCES:
        raise InvalidRequest("Unknown province.")
    if track and track not in TRACKS:
        raise InvalidRequest("Unknown field.")
    if company and not COMPANY_PATTERN.match(company):
        raise InvalidRequest("Unknown company.")
    months: int | None = None
    if months_raw not in (None, ""):
        try:
            months = int(str(months_raw))
        except ValueError:
            raise InvalidRequest("Length must be a number of months.") from None
        if not 1 <= months <= 24:
            raise InvalidRequest("Length must be between 1 and 24 months.")
    return Filters(term=term, province=province, months=months, track=track, company=company)


def filters_from_dict(data: dict[str, Any]) -> Filters:
    return normalize_filters(data)


def new_token() -> str:
    return secrets.token_urlsafe(32)


def _split(value: Any) -> list[str]:
    return [v for v in str(value or "").split(";") if v]


def matches(posting: dict[str, Any], f: Filters) -> bool:
    """Same rules as the board: a remote-in-Canada posting counts for every province; a stated
    range offers every length between its ends; a posting that doesn't state a length doesn't match
    a length filter."""
    if f.term and f.term not in _split(posting.get("terms")):
        return False
    if f.province:
        provinces = _split(posting.get("provinces"))
        if f.province not in provinces and "REMOTE_CA" not in provinces:
            return False
    if f.months is not None:
        options = [float(m) for m in _split(posting.get("duration_months"))]
        if posting.get("duration_is_range") and len(options) == 2:
            if not options[0] <= f.months <= options[1]:
                return False
        elif float(f.months) not in options:
            return False
    if f.track and posting.get("track") != f.track:
        return False
    return not (f.company and posting.get("employer_id") != f.company)


def describe(f: Filters, company_name: str | None = None) -> str:
    parts = [
        f.term or "",
        PROVINCES.get(f.province or "", ""),
        f"{f.months} months" if f.months else "",
        TRACKS.get(f.track or "", ""),
        company_name or f.company or "",
    ]
    return " · ".join(p for p in parts if p) or "every new co-op and internship"


@dataclass(frozen=True)
class Links:
    """Where links in emails point. `api` serves confirm/unsubscribe; `site` is the public board."""

    site: str
    api: str

    def confirm(self, token: str) -> str:
        return f"{self.api.rstrip('/')}/confirm?token={token}"

    def unsubscribe(self, token: str) -> str:
        return f"{self.api.rstrip('/')}/unsubscribe?token={token}"

    def job(self, posting_id: str) -> str:
        return f"{self.site.rstrip('/')}/jobs/{posting_id}/"


def _footer(links: Links, token: str) -> tuple[str, str]:
    stop = links.unsubscribe(token)
    text = f"\n--\n{SENDER_LINE} ({PROJECT_URL}). Contact: {PROJECT_URL}/issues\nStop these emails: {stop}\n"
    page = (
        f'<p style="color:#555;font-size:13px">{html.escape(SENDER_LINE)} · '
        f'<a href="{html.escape(PROJECT_URL)}">About</a> · <a href="{html.escape(PROJECT_URL)}/issues">Contact</a><br>'
        f'<a href="{html.escape(stop)}">Unsubscribe</a> with one click.</p>'
    )
    return text, page


def confirmation_email(f: Filters, links: Links, token: str) -> tuple[str, str, str]:
    """Subject, text and HTML of the email that turns a pending subscription on."""
    what = describe(f)
    url = links.confirm(token)
    subject = "Confirm your Co-op Radar alert"
    text = (
        f"Someone (hopefully you) asked for an email when new postings match: {what}.\n\n"
        f"Confirm: {url}\n\nIf this wasn't you, ignore this email and nothing will be sent.\n"
    )
    page = (
        f"<p>Someone (hopefully you) asked for an email when new postings match: "
        f"<strong>{html.escape(what)}</strong>.</p>"
        f'<p><a href="{html.escape(url)}">Confirm my alert</a></p>'
        "<p>If this wasn't you, ignore this email and nothing will be sent.</p>"
    )
    foot_text, foot_html = _footer(links, token)
    return subject, text + foot_text, page + foot_html


def digest_email(postings: list[dict[str, Any]], f: Filters, links: Links, token: str) -> tuple[str, str, str]:
    """Subject, text and HTML of a digest. Shows at most MAX_PER_EMAIL postings, newest first."""
    shown = postings[:MAX_PER_EMAIL]
    n = len(postings)
    subject = f"{n} new {'posting' if n == 1 else 'postings'}: {describe(f)}"
    lines, items = [], []
    for p in shown:
        length = "length not stated" if not p.get("duration_months") else f"{p['duration_months'].replace(';', '/')} mo"
        meta = f"{p.get('employer') or p.get('employer_id')} · {p.get('term') or 'term not stated'} · {length}"
        url = links.job(str(p["id"]))
        lines.append(f"- {p['title']}\n  {meta}\n  {url}")
        items.append(
            f'<li style="margin-bottom:10px"><a href="{html.escape(url)}"><strong>{html.escape(str(p["title"]))}'
            f'</strong></a><br><span style="color:#555">{html.escape(meta)}</span></li>'
        )
    more = n - len(shown)
    tail = f"\nAnd {more} more on the board: {links.site}\n" if more else ""
    text = f"New since your last email ({describe(f)}):\n\n" + "\n".join(lines) + "\n" + tail
    page = (
        f"<p>New since your last email (<strong>{html.escape(describe(f))}</strong>):</p>"
        f"<ul>{''.join(items)}</ul>"
        + (f'<p>And {more} more on <a href="{html.escape(links.site)}">the board</a>.</p>' if more else "")
    )
    foot_text, foot_html = _footer(links, token)
    return subject, text + foot_text, page + foot_html
