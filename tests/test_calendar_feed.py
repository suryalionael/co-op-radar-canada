"""The calendar feeds are valid iCalendar and byte-for-byte stable."""

from __future__ import annotations

import datetime as dt
from typing import Any

from pipeline.calendar_feed import escape, fold, next_start, programs_ics, windows_ics

SITE = "https://co-op-radar-canada.vercel.app"
STAMP = dt.date(2026, 12, 6)


def company(slug: str, start: int, end: int, source: str = "researched") -> dict[str, object]:
    return {"slug": slug, "name": f"{slug.title()}, Inc.", "basis": "from 6 postings, 2025–2026",
            "window": {"start": start, "end": end, "source": source}}  # fmt: skip


def test_escape_and_fold() -> None:
    assert escape("a, b; c\\d\nline") == "a\\, b\\; c\\\\d\\nline"
    long = "SUMMARY:" + "é" * 80
    folded = fold(long)
    assert all(len(part.encode()) <= 75 for part in folded.split("\r\n"))
    assert folded.replace("\r\n ", "") == long


def test_next_start_wraps_and_keeps_an_open_window() -> None:
    assert next_start(9, 11, dt.date(2026, 12, 6)) == dt.date(2027, 9, 1)  # over: next year
    assert next_start(11, 1, dt.date(2026, 12, 6)) == dt.date(2026, 11, 1)  # open now (Nov–Jan)
    assert next_start(11, 1, dt.date(2027, 1, 15)) == dt.date(2026, 11, 1)  # still open in January
    assert next_start(1, 2, dt.date(2026, 12, 6)) == dt.date(2027, 1, 1)


def test_windows_feed() -> None:
    text = windows_ics([company("shopify", 9, 11), {"slug": "none", "name": "N", "window": None}], SITE, STAMP, STAMP)
    assert text.startswith("BEGIN:VCALENDAR\r\n") and text.endswith("END:VCALENDAR\r\n")
    assert "\n" not in text.replace("\r\n", "")
    assert text.count("BEGIN:VEVENT") == 1
    assert "UID:window-shopify@co-op-radar-canada" in text
    assert "DTSTART;VALUE=DATE:20270901" in text and "RRULE:FREQ=YEARLY" in text
    assert "SUMMARY:Shopify\\, Inc. usually hires students (Sep–Nov)" in text
    assert text == windows_ics([company("shopify", 9, 11)], SITE, STAMP, STAMP)  # stable bytes


def test_programs_feed_only_lists_programs_with_a_date() -> None:
    programs: list[dict[str, Any]] = [
        {"program_id": "rbc", "name": "RBC Summer", "url": "https://rbc.example/jobs", "expected_open": "2027-01-15",
         "expected_open_src": "last year's opening"},
        {"program_id": "td", "name": "TD", "url": "https://td.example", "expected_open": None},
    ]  # fmt: skip
    text = programs_ics(programs, SITE, STAMP)
    assert text.count("BEGIN:VEVENT") == 1
    assert "DTSTART;VALUE=DATE:20270115" in text and "DTEND;VALUE=DATE:20270116" in text
    assert "SUMMARY:Opens: RBC Summer" in text
