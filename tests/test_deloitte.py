"""Deloitte Canada job feed (ADR 0013): items shaped like careers.deloitte.ca/sitemap.xml on 2026-12-15."""

from __future__ import annotations

from collections.abc import Callable

import httpx
import pytest

from pipeline.models import Source
from pipeline.sources import deloitte
from pipeline.sources.http import FetchError, PoliteClient

TOKEN = "careers.deloitte.ca"


def item(title: str, link_id: str, header: str) -> str:
    # The feed escapes the description's HTML inside CDATA, as Deloitte's does.
    body = f"&lt;p&gt;{header}&lt;/p&gt;&lt;p&gt;Our Purpose&lt;/p&gt;&lt;p&gt;Body text.&lt;/p&gt;"
    return (
        f"<item><title>{title}</title><description><![CDATA[{body}]]></description>"
        f"<link>https://careers.deloitte.ca/job/Toronto/{link_id}/</link><guid>{link_id}</guid>"
        f"<g:id>{link_id}</g:id><g:expiration_date>2027-01-14</g:expiration_date>"
        f"<g:employer>Deloitte</g:employer><g:location>Toronto, ON, CA, M5H 0A9</g:location></item>"
    )


def en(job_type: str, ref: str, places: str) -> str:
    return (
        f"&lt;strong&gt;Job Type: &lt;/strong&gt;{job_type}&lt;br&gt;&lt;strong&gt;Work Model: &lt;/strong&gt;Hybrid"
        f"&lt;br&gt;&lt;strong&gt;Reference code: &lt;/strong&gt;{ref}&lt;br&gt;&lt;strong&gt;Primary Location: "
        f"&lt;/strong&gt;Toronto, ON&lt;br&gt;&lt;strong&gt;All Available Locations: &lt;/strong&gt;{places}"
    )


def fr(job_type: str, ref: str, places: str) -> str:
    return (
        f"Type de poste : {job_type}&lt;br&gt;Modèle de travail : Hybride&lt;br&gt;Numéro de demande : {ref}"
        f"&lt;br&gt;Lieu principal : Toronto, ON&lt;br&gt;Emplacements additionnels : {places}"
    )


FEED = (
    '<?xml version="1.0" encoding="UTF-8" ?><rss version="2.0" xmlns:g="http://base.google.com/ns/1.0"><channel>'
    + item("Analyst Intern, Analytic Insights - Summer 2027 - Toronto (Toronto, ON, CA, M5H 0A9)", "1457358100",
           en("Co-op/Intern", "136289", "Toronto, ON; Vancouver, BC"))
    + item("Analyste stagiaire, Analyse - Été 2027 (Toronto, ON, CA, M5H 0A9)", "1457358200",
           fr("Stagiaire en alternance/stagiaire", "136289", "Toronto, ON; Vancouver, BC"))
    + item("Analyste stagiaire, Seulement en français - Été 2027 (Montréal, QC, CA, H3B 4T9)", "1457000001",
           fr("Stagiaire en alternance/stagiaire", "136500", "Montréal, QC"))
    + item("Analyst/Consultant, Valuations - New Grad Fall 2027 (Toronto, ON, CA, M5H 0A9)", "1457000002",
           en("New Graduate", "136328", "Toronto, ON"))
    + item("Specialist, National Events (18 Month Contract) (Montreal, QC, CA, H3B 4T9)", "1457000003",
           en("Internal Secondment", "135807", "Montreal, QC"))
    + item("Student talent community: future opportunities (Toronto, ON, CA, M5H 0A9)", "1198038900",
           "Join our talent community.")
    + "</channel></rss>"
)  # fmt: skip


def mock(handler: Callable[[httpx.Request], httpx.Response]) -> PoliteClient:
    return PoliteClient(min_interval=0, client=httpx.Client(transport=httpx.MockTransport(handler)))


def test_one_posting_per_reference_code_preferring_english() -> None:
    postings = deloitte.parse(FEED, "deloitte_canada", TOKEN)
    assert [p.source_job_id for p in postings] == ["136289", "136500"]
    main = postings[0]
    assert main.source is Source.deloitte
    assert main.title == "Analyst Intern, Analytic Insights - Summer 2027 - Toronto"
    assert main.url == "https://careers.deloitte.ca/job/Toronto/1457358100/"
    assert main.location_raw == "Toronto, ON / Vancouver, BC"
    assert main.raw["copies"] == 2 and "description" not in main.raw
    assert "Our Purpose" in main.description_html
    assert deloitte.job_fields(main.raw).employment_type_raw == "Co-op/Intern"


def test_new_grads_secondments_and_the_talent_community_are_left_out() -> None:
    titles = " ".join(p.title for p in deloitte.parse(FEED, "deloitte_canada", TOKEN))
    assert "New Grad" not in titles and "Secondment" not in titles and "talent community" not in titles


def test_the_token_is_fixed_to_deloittes_host() -> None:
    assert deloitte.board_url(TOKEN) == "https://careers.deloitte.ca/"
    with pytest.raises(ValueError, match="must be"):
        deloitte.parse(FEED, "deloitte_canada", "evil.example.com")


def test_fetch_reads_robots_then_the_feed_once() -> None:
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.url.path)
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow: /applybutton/\n")
        return httpx.Response(200, text=FEED)

    client = mock(handler)
    count, postings = deloitte.fetch(client, "deloitte_canada", TOKEN)
    assert (count, len(postings)) == (6, 2)
    assert seen == ["/robots.txt", "/sitemap.xml"]


def test_a_refused_feed_is_a_fetch_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="") if request.url.path == "/robots.txt" else httpx.Response(429)

    with pytest.raises(FetchError):
        deloitte.fetch(
            PoliteClient(min_interval=0, client=httpx.Client(transport=httpx.MockTransport(handler))),
            "deloitte_canada",
            TOKEN,
        )
