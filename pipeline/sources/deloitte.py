"""Deloitte Canada's published job feed (ADR 0013).

careers.deloitte.ca/sitemap.xml is an RSS 2.0 feed with Google Base fields that lists every open job in
one file. One request a day reads all of them; no job page is fetched. Each item's description opens
with a header that gives the job type, the reference code and every location, in English
("Job Type", "Reference code", "All Available Locations") or French ("Type de poste",
"Numéro de demande", "Emplacements additionnels"). The English and French copies of a role share the
reference code, so each code becomes one posting, with the English copy's title and link.

The host is fixed, so a sheet edit can never point the reader anywhere else. The full description is
stored raw for re-extraction but never published (ADR 0013, as ADR 0012 for Workday).
"""

from __future__ import annotations

import html
import re
from typing import Any
from xml.etree import ElementTree

from pipeline.models import RawPosting, Source
from pipeline.sources.common import JobFields, join_locations, text_or_none, without
from pipeline.sources.http import FetchError, PoliteClient

HOST = "careers.deloitte.ca"
FEED_URL = f"https://{HOST}/sitemap.xml"
G = "{http://base.google.com/ns/1.0}"
HEADER = {
    "job_type": re.compile(r"(?:Job Type|Type de poste)\s*:\s*(.*?)\s*(?:Work Model|Modèle de travail)\b"),
    "ref": re.compile(r"(?:Reference code|Numéro de demande)\s*:\s*(\d+)"),
    "locations": re.compile(
        r"(?:All Available Locations|Emplacements additionnels)\s*:\s*(.*?)\s*(?:Our Purpose|Notre raison|$)"
    ),
}
FRENCH = re.compile(r"Type de poste\s*:")
STUDENT_TYPE = re.compile(r"co-?op|\bintern\b|stagiaire", re.IGNORECASE)  # not "Internal Secondment"
TRAILING_PLACE = re.compile(r"\s*\(([^()]*,\s*CA[^()]*)\)\s*$")  # "Title (Toronto, ON, CA, M5H 0A9)"


def check_token(token: str) -> None:
    if token != HOST:
        raise ValueError(f"deloitte board_token must be {HOST!r} (got {token!r})")


def board_url(token: str) -> str:
    check_token(token)
    return f"https://{HOST}/"


def _header(description_html: str) -> dict[str, str]:
    text = " ".join(re.sub(r"<[^>]+>", " ", html.unescape(description_html[:3000])).split())
    return {k: m.group(1).strip() for k, rx in HEADER.items() if (m := rx.search(text))}


def split_title(title: str) -> tuple[str, str]:
    """'Analyst Intern (Toronto, ON, CA, M5H 0A9)' -> ('Analyst Intern', 'Toronto, ON, CA, M5H 0A9')."""
    m = TRAILING_PLACE.search(title)
    return (title[: m.start()].strip(), m.group(1)) if m else (title.strip(), "")


def is_student_type(job_type: str) -> bool:
    """Deloitte's own job type decides: "Co-op/Intern" or "Stagiaire en alternance/stagiaire", not "New Graduate"."""
    return bool(STUDENT_TYPE.search(job_type))


def items(feed_xml: str) -> list[dict[str, Any]]:
    """Every feed item as a dict, with its parsed header."""
    try:
        root = ElementTree.fromstring(feed_xml)
    except ElementTree.ParseError as e:
        raise ValueError(f"feed is not XML: {e}") from e
    out = []
    for item in root.iter("item"):
        description = item.findtext("description") or ""
        title, place = split_title(item.findtext("title") or "")
        out.append(
            {
                "title": title,
                "place": place,
                "link": (item.findtext("link") or "").strip(),
                "id": item.findtext(f"{G}id") or item.findtext("guid"),
                "expiration_date": item.findtext(f"{G}expiration_date"),
                "french": bool(FRENCH.search(html.unescape(description[:3000]))),
                "description": description,
                **_header(description),
            }
        )
    return out


def parse(feed_xml: str, employer_id: str, token: str) -> list[RawPosting]:
    """One posting per reference code whose job type is co-op or intern, preferring the English copy."""
    check_token(token)
    by_ref: dict[str, list[dict[str, Any]]] = {}
    for it in items(feed_xml):
        if it.get("ref") and it["link"].startswith(f"https://{HOST}/job/"):
            by_ref.setdefault(it["ref"], []).append(it)
    postings = []
    for ref, copies in by_ref.items():
        main = min(copies, key=lambda c: c["french"])  # English first
        if not is_student_type(main.get("job_type", "")):
            continue
        postings.append(
            RawPosting(
                source=Source.deloitte,
                board_token=token,
                employer_id=employer_id,
                source_job_id=ref,
                title=html.unescape(main["title"]),
                url=main["link"],
                location_raw=join_locations(main["locations"].split(";") if main.get("locations") else [main["place"]]),
                description_html=html.unescape(main["description"]),
                raw=without(main, "description") | {"copies": len(copies)},
            )
        )
    return postings


def job_fields(j: dict[str, Any]) -> JobFields:
    return JobFields(employment_type_raw=text_or_none(j.get("job_type")))  # e.g. "Co-op/Intern"


def fetch(client: PoliteClient, employer_id: str, token: str) -> tuple[int, list[RawPosting]]:
    """Return (items in the feed, student postings). Raises FetchError or ValueError on failure."""
    check_token(token)
    if not client.allowed_by_robots(FEED_URL):
        raise FetchError(f"robots.txt disallows {FEED_URL}")
    text = client.get(FEED_URL).text
    return len(items(text)), parse(text, employer_id, token)
