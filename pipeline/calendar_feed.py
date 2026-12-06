"""Calendar feeds (iCalendar, RFC 5545) that students can subscribe to in Google or Apple Calendar.

    site/public/calendar/hiring-windows.ics   one yearly event per company hiring window
    site/public/calendar/programs.ics         one event per big program's expected opening date

The feeds are static files rebuilt with the site data. Output depends only on the data (DTSTAMP is
the data day), so an unchanged day writes identical bytes and triggers no deploy.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterable
from typing import Any

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
PRODID = "-//Co-op Radar Canada//Calendar feed//EN"


def escape(text: str) -> str:
    """TEXT value escaping (RFC 5545 3.3.11)."""
    return (
        text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\r\n", "\\n").replace("\n", "\\n")
    )


def fold(line: str) -> str:
    """Split a content line into 75-octet pieces, continuation lines starting with a space (3.1)."""
    out: list[str] = []
    current = b""
    for ch in line:
        b = ch.encode("utf-8")
        if len(current) + len(b) > (75 if not out else 74):
            out.append(current.decode("utf-8"))
            current = b""
        current += b
    out.append(current.decode("utf-8"))
    return "\r\n ".join(out)


def _day(d: dt.date) -> str:
    return d.strftime("%Y%m%d")


def calendar(name: str, events: Iterable[list[str]], stamp: dt.date) -> str:
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", f"PRODID:{PRODID}", "CALSCALE:GREGORIAN", "METHOD:PUBLISH",
             f"X-WR-CALNAME:{escape(name)}", "X-WR-TIMEZONE:America/Toronto"]  # fmt: skip
    for props in events:
        lines += ["BEGIN:VEVENT", f"DTSTAMP:{_day(stamp)}T000000Z", *props, "END:VEVENT"]
    lines.append("END:VCALENDAR")
    return "".join(fold(line) + "\r\n" for line in lines)


def _all_day(uid: str, start: dt.date, summary: str, url: str, description: str) -> list[str]:
    return [
        f"UID:{uid}@co-op-radar-canada",
        f"DTSTART;VALUE=DATE:{_day(start)}",
        f"DTEND;VALUE=DATE:{_day(start + dt.timedelta(days=1))}",
        f"SUMMARY:{escape(summary)}",
        f"URL:{url}",
        f"DESCRIPTION:{escape(description)}",
        "TRANSP:TRANSPARENT",
    ]


def programs_ics(programs: list[dict[str, Any]], site_url: str, stamp: dt.date) -> str:
    events = []
    for p in sorted(programs, key=lambda p: p["program_id"]):
        if not p.get("expected_open"):
            continue
        start = dt.date.fromisoformat(str(p["expected_open"]))
        note = f"Expected from: {p['expected_open_src']}. " if p.get("expected_open_src") else ""
        description = f"{note}Program page: {p['url']}\nTracked by Co-op Radar: {site_url}/programs/"
        events.append(_all_day(f"program-{p['program_id']}", start, f"Opens: {p['name']}", p["url"], description))
    return calendar("Co-op Radar: student program openings", events, stamp)


def next_start(start_month: int, end_month: int, today: dt.date) -> dt.date:
    """The first day of the current window if it's open now, else of the next one."""
    months = (end_month - start_month) % 12 + 1
    for year in (today.year - 1, today.year, today.year + 1):
        first = dt.date(year, start_month, 1)
        last_month_index = start_month - 1 + months  # months after January of `year`
        end = dt.date(year + (last_month_index - 1) // 12, (last_month_index - 1) % 12 + 1, 1)
        if (end.year, end.month) >= (today.year, today.month):
            return first
    raise AssertionError("unreachable")


def windows_ics(companies: list[dict[str, Any]], site_url: str, stamp: dt.date, today: dt.date) -> str:
    events = []
    for c in sorted(companies, key=lambda c: c["slug"]):
        w = c.get("window")
        if not w:
            continue
        span = MONTHS[w["start"] - 1] if w["start"] == w["end"] else f"{MONTHS[w['start'] - 1]}–{MONTHS[w['end'] - 1]}"
        basis = "Researched by the Co-op Radar team." if w["source"] == "researched" else f"Built {c['basis']}."
        page = f"{site_url}/companies/{c['slug']}/"
        props = _all_day(
            f"window-{c['slug']}",
            next_start(w["start"], w["end"], today),
            f"{c['name']} usually hires students ({span})",
            page,
            f"{basis}\nOpen roles and the hiring calendar: {page}",
        )
        events.append([*props, "RRULE:FREQ=YEARLY"])
    return calendar("Co-op Radar: company hiring seasons", events, stamp)
