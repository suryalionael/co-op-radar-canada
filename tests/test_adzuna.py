"""The Adzuna reader (ADR 0015): what it keeps, what it drops, and that the key never leaks."""

from __future__ import annotations

import datetime as dt
from typing import Any

import httpx
import pytest

from pipeline.sources import adzuna
from pipeline.sources.http import FetchError, PoliteClient


def result(**over: Any) -> dict[str, Any]:
    base = {
        "id": "4001",
        "title": "Software Developer Co-op (Summer 2027)",
        "company": {"display_name": "Maple Robotics Inc."},
        "location": {"display_name": "Waterloo, Ontario"},
        "created": "2026-12-30T14:00:00Z",
        "redirect_url": "http://www.adzuna.ca/land/ad/4001?se=x",
        "salary_min": 24.0,
        "salary_max": 28.0,
        "salary_is_predicted": "0",
        "description": "A snippet we never keep",
    }
    return base | over


def test_keeps_student_listing_with_only_the_shown_fields() -> None:
    [listing] = adzuna.parse({"results": [result()]}, tracked=set())
    assert listing == {
        "id": "4001",
        "title": "Software Developer Co-op (Summer 2027)",
        "company": "Maple Robotics Inc.",
        "location": "Waterloo, Ontario",
        "posted": "2026-12-30",
        "url": "https://www.adzuna.ca/land/ad/4001?se=x",
    }


def test_drops_non_student_tracked_and_foreign_links() -> None:
    results = [
        result(id="1", title="Senior Software Engineer"),
        result(id="2", company={"display_name": "Shopify Canada"}),
        result(id="3", redirect_url="https://www.indeed.com/viewjob?jk=1"),
        result(id="4", redirect_url=""),
    ]
    assert adzuna.parse({"results": results}, tracked={adzuna.company_key("Shopify")}) == []


def test_company_key_ignores_suffixes_and_punctuation() -> None:
    assert adzuna.company_key("Shopify Inc.") == adzuna.company_key("shopify canada") == "shopify"


def test_current_empties_after_three_days() -> None:
    snap = {"fetched_on": "2027-01-01", "listings": [{"id": "1"}]}
    assert adzuna.current(snap, dt.date(2027, 1, 4)) == [{"id": "1"}]
    assert adzuna.current(snap, dt.date(2027, 1, 5)) == []
    assert adzuna.current(None, dt.date(2027, 1, 1)) == []


def client_for(handler: Any) -> PoliteClient:
    return PoliteClient(min_interval=0, client=httpx.Client(transport=httpx.MockTransport(handler)))


def test_fetch_dedupes_across_searches_and_stops_on_a_short_page() -> None:
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        return httpx.Response(200, json={"results": [result()]})

    listings = adzuna.fetch(client_for(handler), "ID", "KEY", set())
    assert [x["id"] for x in listings] == ["4001"]
    assert len(calls) == len(adzuna.CATEGORIES)  # one short page per category
    assert all(u.startswith("https://api.adzuna.com/v1/api/jobs/ca/search/1?") for u in calls)


def test_fetch_error_never_contains_the_key() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError(f"failed {request.url}")

    with pytest.raises(FetchError) as err:
        adzuna.fetch(client_for(handler), "app-id-123", "secret-key-456", set())
    assert "secret-key-456" not in str(err.value) and "app-id-123" not in str(err.value)


def test_fetch_rejects_a_response_without_results() -> None:
    with pytest.raises(FetchError, match="no results list"):
        adzuna.fetch(client_for(lambda r: httpx.Response(200, json=["not", "an", "object"])), "ID", "KEY", set())
