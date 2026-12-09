"""The postings RSS feed is well-formed, escaped, capped and stable."""

from __future__ import annotations

import datetime as dt
from typing import Any
from xml.etree import ElementTree

from pipeline.rss_feed import MAX_ITEMS, postings_rss, summary

SITE = "https://co-op-radar-canada.vercel.app"
STAMP = dt.date(2026, 12, 8)


def posting(i: int, **kw: Any) -> dict[str, Any]:
    return {"id": f"id{i}", "employer": "AT&T <Canada>", "title": "Data Co-op", "first_seen": "2026-12-07",
            "terms": ["Summer 2027"], "duration_options_months": [4, 8], "provinces": ["ON", "BC"], **kw}  # fmt: skip


def test_feed_is_valid_rss() -> None:
    text = postings_rss([posting(1)], SITE, STAMP)
    channel = ElementTree.fromstring(text).find("channel")
    assert channel is not None
    assert channel.findtext("lastBuildDate") == "Tue, 08 Dec 2026 00:00:00 +0000"
    [item] = channel.findall("item")
    assert item.findtext("title") == "AT&T <Canada>: Data Co-op"  # escaped in XML, intact once parsed
    assert item.findtext("link") == f"{SITE}/jobs/id1/"
    assert item.findtext("guid") == "id1"
    assert item.findtext("pubDate") == "Mon, 07 Dec 2026 00:00:00 +0000"
    assert item.findtext("description") == "Summer 2027 · 4 or 8 months · ON, BC"


def test_summary_leaves_out_what_is_not_stated() -> None:
    assert summary(posting(1, duration_options_months=[], provinces=[])) == "Summer 2027"
    assert summary(posting(1, terms=[], duration_options_months=[], provinces=[])) == "Term and length not stated"


def test_feed_is_capped_and_stable() -> None:
    many = [posting(i) for i in range(MAX_ITEMS + 10)]
    text = postings_rss(many, SITE, STAMP)
    assert text.count("<item>") == MAX_ITEMS
    assert text == postings_rss(many, SITE, STAMP)
