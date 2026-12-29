"""Workday career sites, read the way a search engine reads them (ADR 0012).

Not in use: every approved employer refused us with HTTP 429, so workday is in STOPPED_SOURCES
(pipeline/models.py) and nothing calls this in the daily run. Kept in case an employer gives permission.

Only employers approved in ADR 0012 have a Workday board in the company sheet. For each site:

1. Read the site's published siteMap.xml, the list of job pages the employer gives crawlers.
2. Keep job URLs whose title (read from the URL) looks like a student role.
3. Fetch each kept job page and read its JobPosting JSON-LD block.

Never the undocumented /wday/cxs/ JSON endpoint, never /refreshFacet/, and every URL is checked
against the tenant's robots.txt first. A 403 or 429 stops the whole board for the day.

The board token is "<tenant>.<pod>.<site>[+<site>...]", e.g. "cibc.wd3.campus+search": the host is
always built as <tenant>.<pod>.myworkdayjobs.com, so a sheet cell can never point the fetcher elsewhere.
"""

from __future__ import annotations

import html
import json
import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import unquote, urlsplit
from xml.etree import ElementTree

from pipeline.models import RawPosting, Source
from pipeline.sources.common import JobFields, iso_date, join_locations, text_or_none, without
from pipeline.sources.http import FetchError, PoliteClient

TOKEN = re.compile(r"^([a-z0-9-]+)\.(wd\d{1,3})\.([A-Za-z0-9_-]+(?:\+[A-Za-z0-9_-]+)*)$")
JSON_LD = re.compile(r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>', re.IGNORECASE | re.DOTALL)
SITEMAP_NS = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
# Pre-filter on the URL slug, so non-student jobs cost no request. Seasons catch "Summer 2027 Associate".
SEASON = re.compile(r"\b(?:summer|fall|autumn|winter|été|automne|hiver)\b", re.IGNORECASE)
# Tenants approved in ADR 0012, after their terms and robots.txt were read. Adding one needs a new check and ADR update.
APPROVED_TENANTS = {"cibc", "manulife", "otppb", "investpsp", "tmx"}
STOP_STATUSES = ("HTTP 403", "HTTP 429")
# shortcut: a tenant with more student-looking URLs than this is cut off; raise it if the logs show that.
MAX_JOB_PAGES = 150  # per board per day


class StopBoard(Exception):
    """The employer's server refused us (403/429): stop this board for the day (ADR 0012)."""


@dataclass(frozen=True)
class Board:
    tenant: str
    pod: str
    sites: tuple[str, ...]

    @property
    def host(self) -> str:
        return f"{self.tenant}.{self.pod}.myworkdayjobs.com"

    def site_url(self, site: str) -> str:
        return f"https://{self.host}/{site}"


def parse_token(token: str) -> Board:
    m = TOKEN.match(token)
    if not m:
        raise ValueError(f"bad workday token {token!r}: expected tenant.wdN.site[+site]")
    if m.group(1) not in APPROVED_TENANTS:
        raise ValueError(f"workday tenant {m.group(1)!r} is not approved in ADR 0012")
    return Board(m.group(1), m.group(2), tuple(m.group(3).split("+")))


def board_url(token: str) -> str:
    """The first site's public landing page, for the site's company card."""
    board = parse_token(token)
    return board.site_url(board.sites[0])


def sitemap_urls(xml_text: str, board: Board, site: str) -> list[str]:
    """Job-page URLs from a siteMap.xml, kept only if they are on this tenant and under /<site>/job/."""
    try:
        root = ElementTree.fromstring(xml_text)
    except ElementTree.ParseError as e:
        raise ValueError(f"sitemap is not XML: {e}") from e
    prefix = f"/{site}/job/"
    out = []
    for loc in root.iter(f"{SITEMAP_NS}loc"):
        url = (loc.text or "").strip()
        parts = urlsplit(url)
        if parts.scheme == "https" and parts.netloc == board.host and parts.path.startswith(prefix):
            out.append(url)
    return out


def slug_title(url: str) -> str:
    """The job title as the URL spells it: '/campus/job/Toronto-ON/Summer-2027-Intern_R123' -> 'Summer 2027 Intern'."""
    last = unquote(urlsplit(url).path.rstrip("/").rsplit("/", 1)[-1])
    return last.rsplit("_", 1)[0].replace("-", " ").strip()


def slug_location(url: str) -> str:
    """'/campus/job/Toronto-ON/...' -> 'Toronto, ON'. Empty when the URL has no location segment."""
    segments = urlsplit(url).path.strip("/").split("/")
    if len(segments) < 4:
        return ""
    loc = unquote(segments[2])
    city, _, region = loc.rpartition("-")
    return f"{city.replace('-', ' ')}, {region}" if city and len(region) == 2 else loc.replace("-", " ")


def job_id(url: str) -> str:
    return unquote(urlsplit(url).path.rstrip("/").rsplit("_", 1)[-1])


def looks_like_student(url: str) -> bool:
    # Imported here, not at the top: pipeline.extract imports pipeline.sources.
    from pipeline.extract.role_type import extract_role_type

    title = slug_title(url)
    return extract_role_type(title).is_student_role or bool(SEASON.search(title))


def job_posting(page_html: str) -> dict[str, Any] | None:
    """The page's JobPosting JSON-LD block, or None."""
    for block in JSON_LD.findall(page_html):
        try:
            data = json.loads(block)
        except ValueError:
            continue
        for item in data if isinstance(data, list) else [data]:
            if isinstance(item, dict) and item.get("@type") == "JobPosting":
                return item
    return None


def _clean(value: Any) -> str:
    """Decode HTML entities left in JSON strings ('&nbsp;') and collapse spaces."""
    return " ".join(html.unescape(str(value or "")).split())


def _description_html(value: Any) -> str:
    text = html.unescape(str(value or "")).strip()
    if "<" in text:
        return text
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    return "\n".join("<p>" + html.escape(p).replace("\n", "<br>") + "</p>" for p in paragraphs)


def _places(job: dict[str, Any]) -> list[str]:
    places = job.get("jobLocation") or []
    out = []
    for place in places if isinstance(places, list) else [places]:
        address = place.get("address") if isinstance(place, dict) else None
        if isinstance(address, dict):
            keys = ("addressLocality", "addressRegion", "addressCountry")
            out.append(", ".join(_clean(address.get(k)) for k in keys if address.get(k)))
    return out


def parse_job(job: dict[str, Any], url: str, employer_id: str, token: str) -> RawPosting:
    return RawPosting(
        source=Source.workday,
        board_token=token,
        employer_id=employer_id,
        source_job_id=job_id(url),
        title=_clean(job.get("title")) or slug_title(url),
        url=url,
        location_raw=join_locations([slug_location(url), *_places(job)]),
        description_html=_description_html(job.get("description")),
        raw=without(job, "description"),
    )


def job_fields(j: dict[str, Any]) -> JobFields:
    return JobFields(
        employment_type_raw=text_or_none(j.get("employmentType")),  # schema.org value, e.g. "FULL_TIME"
        posted_on=iso_date(j.get("datePosted")),
    )


def _get(client: PoliteClient, url: str) -> str:
    if not client.allowed_by_robots(url):
        raise FetchError(f"robots.txt disallows {url}")
    try:
        return client.get(url).text
    except FetchError as e:
        if str(e).startswith(STOP_STATUSES):
            raise StopBoard(str(e)) from e
        raise


def fetch(client: PoliteClient, employer_id: str, token: str) -> tuple[int, list[RawPosting]]:
    """Return (job URLs in the sitemaps, student-looking postings read). Raises FetchError or ValueError on failure."""
    board = parse_token(token)
    urls: list[str] = []
    for site in board.sites:
        try:
            urls += sitemap_urls(_get(client, f"{board.site_url(site)}/siteMap.xml"), board, site)
        except StopBoard as e:
            raise FetchError(f"stopped: {e}") from e
    candidates = list(dict.fromkeys(u for u in urls if looks_like_student(u)))[:MAX_JOB_PAGES]
    postings = []
    for url in candidates:
        try:
            job = job_posting(_get(client, url))
        except StopBoard as e:
            raise FetchError(f"stopped: {e}") from e
        except FetchError:
            continue  # a job closed since the sitemap was written (404): skip it, keep the board
        if job is not None:
            postings.append(parse_job(job, url, employer_id, token))
    return len(urls), postings
