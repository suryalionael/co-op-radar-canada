"""Postings added by hand after review: links a person checked and entered in config/submissions.csv.

This is for employers whose boards the pipeline may not read (RBC's terms forbid automated
access, ADR 0012) or does not read yet. Nothing is fetched: every field comes from the row,
so a row says only what the person entering it saw.

Every daily fetch lists each row whose `until` date has not passed (blank means no end date),
so a submission stays open until its closing date or until its row is removed. Rows of one
employer form one board, so an expired row is missed like any posting that leaves a board.
"""

from __future__ import annotations

import csv
import datetime as dt
from pathlib import Path
from typing import Any

from pipeline.models import BoardFetch, RawPosting, Source
from pipeline.sources.common import JobFields, text_or_none

COLUMNS = ("employer_id", "url", "title", "location", "posted", "until", "added", "note")


def read_rows(path: Path) -> list[dict[str, str]]:
    """The file's rows with every column present and stripped. Raises ValueError on a bad header."""
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        if tuple(reader.fieldnames or ()) != COLUMNS:
            raise ValueError(f"{path.name}: columns must be {', '.join(COLUMNS)}")
        return [{k: (row.get(k) or "").strip() for k in COLUMNS} for row in reader]


def check(rows: list[dict[str, str]]) -> list[str]:
    """Problems that make a row unusable: missing fields, bad dates, a URL seen twice."""
    problems, urls = [], set()
    for n, row in enumerate(rows, start=2):  # line 1 is the header
        for key in ("employer_id", "url", "title", "location", "added"):
            if not row[key]:
                problems.append(f"line {n}: {key} is empty")
        if row["url"] and not row["url"].startswith("https://"):
            problems.append(f"line {n}: url must start with https://")
        if row["url"] in urls:
            problems.append(f"line {n}: {row['url']} is listed twice")
        urls.add(row["url"])
        for key in ("posted", "until", "added"):
            if row[key]:
                try:
                    dt.date.fromisoformat(row[key])
                except ValueError:
                    problems.append(f"line {n}: {key} is not a YYYY-MM-DD date")
    return problems


def posting(row: dict[str, str]) -> RawPosting:
    return RawPosting(
        source=Source.submission,
        board_token=row["employer_id"],
        employer_id=row["employer_id"],
        source_job_id=row["url"],
        title=row["title"],
        url=row["url"],
        location_raw=row["location"],
        raw={"posted": row["posted"], "added": row["added"], "note": row["note"]},
    )


def load(path: Path, today: dt.date, now: dt.datetime | None = None) -> tuple[list[BoardFetch], list[RawPosting]]:
    """One board per employer, with the rows still listed on `today`. Raises ValueError on a bad file."""
    rows = read_rows(path)
    problems = check(rows)
    if problems:
        raise ValueError("; ".join(problems))
    fetched_at = now or dt.datetime.now(dt.UTC)
    by_employer: dict[str, list[dict[str, str]]] = {}
    for row in rows:
        by_employer.setdefault(row["employer_id"], []).append(row)
    boards, postings = [], []
    for employer_id, group in sorted(by_employer.items()):
        listed = [posting(r) for r in group if not r["until"] or dt.date.fromisoformat(r["until"]) >= today]
        # job_count counts every row, so a board whose rows have all expired still closes them.
        boards.append(
            BoardFetch(
                source=Source.submission,
                board_token=employer_id,
                employer_id=employer_id,
                fetched_at=fetched_at,
                ok=True,
                job_count=len(group),
                kept_count=len(listed),
            )
        )
        postings.extend(listed)
    return boards, postings


REVIEWED_TYPE = "Student (reviewed submission)"  # a row goes in only after a person checked it is a student posting


def job_fields(j: dict[str, Any]) -> JobFields:
    posted = text_or_none(j.get("posted"))
    return JobFields(employment_type_raw=REVIEWED_TYPE, posted_on=dt.date.fromisoformat(posted) if posted else None)
