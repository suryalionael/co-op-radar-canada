"""An RSS 2.0 feed of the newest open postings, for feed readers (site/public/feed.xml).

Each item links to the posting's page on this site, which links on to the employer. Output depends
only on the data (dates come from first_seen and the data day), so an unchanged day writes identical
bytes and triggers no deploy.
"""

from __future__ import annotations

import datetime as dt
from email.utils import format_datetime
from typing import Any
from xml.sax.saxutils import escape

MAX_ITEMS = 50


def _date(day: dt.date) -> str:
    return format_datetime(dt.datetime(day.year, day.month, day.day, tzinfo=dt.UTC))


def summary(p: dict[str, Any]) -> str:
    """'Summer 2027 · 4 or 8 months · ON, BC', leaving out what the posting doesn't state."""
    months = p.get("duration_options_months") or []
    parts = [
        " or ".join(p.get("terms") or []),
        f"{' or '.join(str(m) for m in months)} months" if months else "",
        ", ".join(p.get("provinces") or []),
    ]
    return " · ".join(x for x in parts if x) or "Term and length not stated"


def postings_rss(postings: list[dict[str, Any]], site_url: str, stamp: dt.date) -> str:
    """Newest MAX_ITEMS postings; `postings` is already sorted newest first."""
    items = []
    for p in postings[:MAX_ITEMS]:
        link = f"{site_url}/jobs/{p['id']}/"
        items.append(
            "<item>"
            f"<title>{escape(p['employer'])}: {escape(p['title'])}</title>"
            f"<link>{escape(link)}</link>"
            f'<guid isPermaLink="false">{escape(p["id"])}</guid>'
            f"<pubDate>{_date(dt.date.fromisoformat(p['first_seen']))}</pubDate>"
            f"<description>{escape(summary(p))}</description>"
            "</item>"
        )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom"><channel>'
        "<title>Co-op Radar Canada: new postings</title>"
        f"<link>{escape(site_url)}/</link>"
        f'<atom:link href="{escape(site_url)}/feed.xml" rel="self" type="application/rss+xml"/>'
        "<description>Canadian tech co-op and internship postings, newest first.</description>"
        "<language>en-ca</language>"
        f"<lastBuildDate>{_date(stamp)}</lastBuildDate>" + "".join(items) + "</channel></rss>\n"
    )
