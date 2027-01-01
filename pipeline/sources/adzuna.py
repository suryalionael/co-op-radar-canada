"""Adzuna's job search API (ADR 0015): listings we show in their own section and never count.

One search per category and page, at most four calls a day. Results never enter the postings ledger,
so no count, stat, feed or warehouse table can include them. Only the fields we show are kept: no
description. Error messages are scrubbed so the key never reaches the run log.
"""

from __future__ import annotations

import datetime as dt
import re
from typing import Any
from urllib.parse import urlencode, urlsplit

from pipeline.extract.role_type import extract_role_type
from pipeline.sources.http import FetchError, PoliteClient

API = "https://api.adzuna.com/v1/api/jobs/ca/search/{page}"
CATEGORIES = ("it-jobs", "engineering-jobs")
PAGES = 2
PER_PAGE = 50
QUERY = "intern internship co-op coop"
MAX_DAYS_OLD = 30
STALE_AFTER_DAYS = 3  # a failed day keeps the last list up this long, then the section empties
LINK_HOSTS = ("adzuna.ca", "adzuna.com")
SUFFIX = re.compile(r"\b(inc|ltd|limited|corp|corporation|co|llc|lp|the|canada)\b")


def search_url(app_id: str, app_key: str, category: str, page: int) -> str:
    params = {
        "app_id": app_id,
        "app_key": app_key,
        "results_per_page": PER_PAGE,
        "what_or": QUERY,
        "category": category,
        "max_days_old": MAX_DAYS_OLD,
        "sort_by": "date",
        "content-type": "application/json",
    }
    return f"{API.format(page=page)}?{urlencode(params)}"


def company_key(name: str) -> str:
    """'Shopify Inc.' and 'Shopify Canada' both give 'shopify'."""
    return " ".join(SUFFIX.sub(" ", re.sub(r"[^a-z0-9]+", " ", name.casefold())).split())


def _link(url: str) -> str | None:
    """Adzuna's own redirect link, upgraded to https; anything pointing elsewhere is dropped."""
    parts = urlsplit(url or "")
    host = parts.hostname or ""
    if not any(host == h or host.endswith(f".{h}") for h in LINK_HOSTS):
        return None
    return parts._replace(scheme="https").geturl()


def parse(payload: Any, tracked: set[str]) -> list[dict[str, Any]]:
    """Student listings from one search response, minus companies we already track."""
    out = []
    for r in payload.get("results", []) if isinstance(payload, dict) else []:
        title = " ".join(str(r.get("title") or "").split())
        company = " ".join(str((r.get("company") or {}).get("display_name") or "").split())
        link = _link(str(r.get("redirect_url") or ""))
        if not (title and company and link and r.get("id")):
            continue
        if not extract_role_type(title).is_student_role or company_key(company) in tracked:
            continue
        out.append(
            {
                "id": str(r["id"]),
                "title": title,
                "company": company,
                "location": (r.get("location") or {}).get("display_name") or None,
                "posted": str(r.get("created") or "")[:10] or None,
                "url": link,
            }
        )
    return out


def fetch(client: PoliteClient, app_id: str, app_key: str, tracked: set[str]) -> list[dict[str, Any]]:
    """Every student listing across the searches, once each. Raises FetchError with the key scrubbed."""
    seen: dict[str, dict[str, Any]] = {}
    for category in CATEGORIES:
        for page in range(1, PAGES + 1):
            try:
                payload = client.get_json(search_url(app_id, app_key, category, page))
            except FetchError as e:
                raise FetchError(str(e).replace(app_key, "***").replace(app_id, "***")) from None
            if not isinstance(payload, dict) or not isinstance(payload.get("results"), list):
                raise FetchError("unexpected response: no results list")
            for listing in parse(payload, tracked):
                seen.setdefault(listing["id"], listing)
            if len(payload.get("results", [])) < PER_PAGE:
                break
    return sorted(seen.values(), key=lambda x: (x["posted"] or "", x["id"]), reverse=True)


def current(snapshot: dict[str, Any] | None, today: dt.date) -> list[dict[str, Any]]:
    """The listings to show today: the last fetch's, unless it is more than STALE_AFTER_DAYS old."""
    if not snapshot or not snapshot.get("fetched_on"):
        return []
    age = (today - dt.date.fromisoformat(snapshot["fetched_on"])).days
    return list(snapshot.get("listings", [])) if 0 <= age <= STALE_AFTER_DAYS else []
