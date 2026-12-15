"""Postings a person checked by hand, from config/submissions.csv.

These are employers Co-op Radar cannot read on its own (RBC's career site blocks automated requests;
Deloitte's feed waits on ADR 0013). Each row was copied from the employer's own posting by a person, who
records the day they checked it. No page is fetched here: the file is the source.

A row is listed on a day when all of these hold:

- the day is on or after `checked_on` (nothing is listed before someone saw it),
- `closed_on` is empty or later than the day,
- `deadline` is empty or not yet passed,
- the row was checked in the last STALE_AFTER_DAYS days, so a row nobody re-checks drops off
  instead of staying open forever.

A row that stops being listed closes through the normal two-miss rule in pipeline/postings.py.
"""

from __future__ import annotations

import csv
import datetime as dt
import html
import re
from pathlib import Path
from typing import Any

from pipeline.models import BoardFetch, RawPosting, Source
from pipeline.sources.common import JobFields, iso_date, text_or_none

STALE_AFTER_DAYS = 21
COLUMNS = (
    "employer_id",
    "title",
    "url",
    "location",
    "posted_on",
    "deadline",
    "term",
    "pay",
    "employment_type",
    "checked_on",
    "closed_on",
)


def _date(value: str) -> dt.date | None:
    return iso_date(value.strip()) if value and value.strip() else None


def job_id(url: str) -> str:
    """The employer's own job id from the URL's last path part: R-0000194713, or 136151 from 136151-en_US."""
    last = url.rstrip("/").rsplit("/", 1)[-1]
    return re.sub(r"-[a-z]{2}_[A-Z]{2}$", "", last)


def read_rows(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as f:
        rows = [{k: (v or "").strip() for k, v in r.items()} for r in csv.DictReader(f)]
    for i, r in enumerate(rows, start=2):
        missing = [c for c in ("employer_id", "title", "url", "location", "checked_on") if not r.get(c)]
        if missing:
            raise ValueError(f"{path.name} line {i}: empty {', '.join(missing)}")
        if not r["url"].startswith("https://"):
            raise ValueError(f"{path.name} line {i}: url must start with https://")
        if _date(r["checked_on"]) is None:
            raise ValueError(f"{path.name} line {i}: checked_on is not a YYYY-MM-DD date")
    return rows


def listed(row: dict[str, str], day: dt.date) -> bool:
    checked = _date(row["checked_on"])
    closed = _date(row.get("closed_on", ""))
    deadline = _date(row.get("deadline", ""))
    if checked is None or day < checked or (day - checked).days > STALE_AFTER_DAYS:
        return False
    if closed is not None and closed <= day:
        return False
    return deadline is None or deadline >= day


def description(row: dict[str, str]) -> str:
    """The checked facts as short text, so the usual extractors read term, length and pay from them.

    Only for extraction: the site never shows it as the posting's description (build_site_data skips submissions).
    """
    lines = [
        ("Term", row.get("term", "")),
        ("Pay", row.get("pay", "")),
        ("Apply by", row.get("deadline", "")),
    ]
    return "".join(f"<p>{label}: {html.escape(value)}</p>" for label, value in lines if value)


def to_raw(row: dict[str, str]) -> RawPosting:
    return RawPosting(
        source=Source.submission,
        board_token=row["employer_id"],
        employer_id=row["employer_id"],
        source_job_id=job_id(row["url"]),
        title=row["title"],
        url=row["url"],
        location_raw=row["location"],
        description_html=description(row),
        raw={k: row.get(k, "") for k in ("posted_on", "deadline", "employment_type", "checked_on")},
    )


def load(path: Path, day: dt.date, now: dt.datetime | None = None) -> tuple[list[BoardFetch], list[RawPosting]]:
    """One board per employer in the file, and the rows listed on `day`.

    job_count is every row the employer has in the file, listed or not, so an employer whose rows have all
    closed still reads as a successful fetch with zero listed (the ledger then closes them), never as a failure.
    """
    rows = read_rows(path)
    fetched_at = now or dt.datetime.combine(day, dt.time(12), tzinfo=dt.UTC)
    by_employer: dict[str, list[dict[str, str]]] = {}
    for r in rows:
        by_employer.setdefault(r["employer_id"], []).append(r)
    boards, postings = [], []
    for employer_id, employer_rows in sorted(by_employer.items()):
        kept = [to_raw(r) for r in employer_rows if listed(r, day)]
        boards.append(
            BoardFetch(
                source=Source.submission,
                board_token=employer_id,
                employer_id=employer_id,
                fetched_at=fetched_at,
                ok=True,
                job_count=len(employer_rows),
                kept_count=len(kept),
            )
        )
        postings.extend(kept)
    return boards, postings


def job_fields(raw: dict[str, Any]) -> JobFields:
    return JobFields(
        employment_type_raw=text_or_none(raw.get("employment_type")),
        posted_on=iso_date(raw.get("posted_on")),
    )
