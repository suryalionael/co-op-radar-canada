"""Workday sitemap source (ADR 0012): fixtures shaped like the CIBC /campus pages checked on 2026-12-07."""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest

from pipeline.models import Source
from pipeline.sources import fetch_board, job_fields, workday
from pipeline.sources.http import PoliteClient

HOST = "https://cibc.wd3.myworkdayjobs.com"
STUDENT = f"{HOST}/campus/job/Toronto-ON/Payments--Summer-2027-Associate_2619549"
COOP = f"{HOST}/campus/job/Toronto-ON/Software-Developer-Co-op--Winter-2027-_R-12345"
SENIOR = f"{HOST}/campus/job/Toronto-ON/Senior-Manager--Payments_2600001"
GONE = f"{HOST}/campus/job/Toronto-ON/Data-Intern_2600002"

ROBOTS = (
    "Sitemap: https://cibc.wd3.myworkdayjobs.com/campus/siteMap.xml\n\n"
    "User-agent: *\nAllow: /campus/\nDisallow: /refreshFacet/\n"
)


def sitemap(*urls: str) -> str:
    locs = "".join(f"<url><loc>{u}</loc></url>" for u in urls)
    return f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{locs}</urlset>'


def page(title: str, description: str = "We’re building a bank.\n\nApply by Dec 11.") -> str:
    block = {
        "@context": "http://schema.org",
        "@type": "JobPosting",
        "title": title,
        "datePosted": "2026-12-04",
        "validThrough": "2026-12-11",
        "employmentType": "FULL_TIME",
        "identifier": {"@type": "PropertyValue", "name": title, "value": "2619549"},
        "hiringOrganization": {"@type": "Organization", "name": "Canadian Imperial Bank of Commerce (Canada)"},
        "jobLocation": {
            "@type": "Place",
            "address": {"@type": "PostalAddress", "addressCountry": "Canada", "addressLocality": "Toronto-141 Bay"},
        },
        "description": description,
    }
    return f'<html><head><script type="application/ld+json">{json.dumps(block)}</script></head><body></body></html>'


def client_for(routes: dict[str, httpx.Response], seen: list[str]) -> PoliteClient:
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        seen.append(url)
        return routes.get(url, httpx.Response(404))

    return PoliteClient(min_interval=0, client=httpx.Client(transport=httpx.MockTransport(handler)))


def routes(**extra: httpx.Response) -> dict[str, httpx.Response]:
    base = {
        f"{HOST}/robots.txt": httpx.Response(200, text=ROBOTS),
        f"{HOST}/campus/siteMap.xml": httpx.Response(
            200, text=sitemap(STUDENT, COOP, SENIOR, GONE, "https://evil.example/campus/job/X/Intern_1", f"{HOST}/x")
        ),
        STUDENT: httpx.Response(200, text=page("Payments, Summer 2027 Associate&nbsp; &nbsp;")),
        COOP: httpx.Response(200, text=page("Software Developer Co-op (Winter 2027)")),
    }
    return base | extra


EMPLOYER: dict[str, Any] = {"id": "cibc", "board_type": "workday", "board_token": "cibc.wd3.campus"}


def test_token_builds_the_host_and_allows_several_sites() -> None:
    board = workday.parse_token("cibc.wd3.campus+search")
    assert board.host == "cibc.wd3.myworkdayjobs.com"
    assert board.sites == ("campus", "search")
    assert workday.board_url("tmx.wd3.TMX_Careers") == "https://tmx.wd3.myworkdayjobs.com/TMX_Careers"


@pytest.mark.parametrize("token", ["td.wd3.TD_Bank_Careers", "sunlife.wd3.Campus", "cibc.campus", "cibc.wd3.a/b"])
def test_unapproved_or_malformed_tokens_are_refused(token: str) -> None:
    with pytest.raises(ValueError):
        workday.parse_token(token)


def test_url_slug_helpers() -> None:
    assert workday.slug_title(STUDENT) == "Payments  Summer 2027 Associate"
    assert workday.slug_location(STUDENT) == "Toronto, ON"
    assert workday.job_id(COOP) == "R-12345"
    assert workday.looks_like_student(STUDENT) and workday.looks_like_student(COOP)
    assert not workday.looks_like_student(SENIOR)


def test_fetch_reads_student_pages_only_and_never_the_json_endpoint() -> None:
    seen: list[str] = []
    status, postings = fetch_board(client_for(routes(), seen), EMPLOYER)

    assert status.ok and status.source is Source.workday
    assert status.job_count == 4  # the off-host URL and the landing page are not job pages
    assert SENIOR not in seen  # filtered on its URL, never requested
    assert GONE in seen  # requested, 404, skipped without failing the board
    assert not any("/wday/cxs/" in u or "evil.example" in u for u in seen)

    by_id = {p.source_job_id: p for p in postings}
    assert set(by_id) == {"2619549", "R-12345"}
    p = by_id["2619549"]
    assert p.title == "Payments, Summer 2027 Associate"  # &nbsp; decoded and trimmed
    assert p.location_raw == "Toronto, ON / Toronto-141 Bay, Canada"
    assert p.url == STUDENT
    assert p.description_html == "<p>We’re building a bank.</p>\n<p>Apply by Dec 11.</p>"
    assert "description" not in p.raw and p.raw["validThrough"] == "2026-12-11"
    fields = job_fields(p)
    assert fields.posted_on is not None and fields.posted_on.isoformat() == "2026-12-04"
    assert fields.employment_type_raw == "FULL_TIME"


@pytest.mark.parametrize("code", [403, 429])
def test_a_refusal_stops_the_board_for_the_day(code: int) -> None:
    seen: list[str] = []
    status, postings = fetch_board(client_for(routes(**{STUDENT: httpx.Response(code)}), seen), EMPLOYER)
    assert not status.ok and "stopped" in (status.error or "")
    assert postings == []


def test_robots_txt_is_obeyed() -> None:
    seen: list[str] = []
    blocked = routes(**{f"{HOST}/robots.txt": httpx.Response(200, text="User-agent: *\nDisallow: /campus/\n")})
    status, _ = fetch_board(client_for(blocked, seen), EMPLOYER)
    assert not status.ok and "robots.txt" in (status.error or "")
    assert seen == [f"{HOST}/robots.txt"]


def test_a_page_without_job_posting_data_is_skipped() -> None:
    seen: list[str] = []
    r = routes(**{COOP: httpx.Response(200, text="<html><body>Loading…</body></html>")})
    status, postings = fetch_board(client_for(r, seen), EMPLOYER)
    assert status.ok and [p.source_job_id for p in postings] == ["2619549"]
