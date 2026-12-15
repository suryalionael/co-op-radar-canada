from __future__ import annotations

import datetime as dt
from pathlib import Path

import pytest

from pipeline.extract import extract_posting
from pipeline.models import Source, Status
from pipeline.postings import PostingLedger
from pipeline.sources import job_fields, keep_canadian, submissions
from pipeline.text import html_to_text

ROOT = Path(__file__).resolve().parent.parent
HEADER = ",".join(submissions.COLUMNS)


def write(tmp_path: Path, *rows: str) -> Path:
    path = tmp_path / "submissions.csv"
    path.write_text("\n".join([HEADER, *rows]) + "\n", encoding="utf-8")
    return path


ROW = (
    'rbc,Summer 2027 Student - Data Analyst,https://jobs.rbc.com/ca/en/job/R-0000194713,"Toronto, ON",'
    '2026-12-14,2027-01-17,May - August 2027 (4 months),,"Student/Co-op, full time",2026-12-14,'
)


def row(**overrides: str) -> dict[str, str]:
    base = dict.fromkeys(submissions.COLUMNS, "")
    base.update(employer_id="rbc", title="t", url="https://x.ca/job/1", location="Toronto, ON", checked_on="2026-12-14")
    base.update(overrides)
    return base


@pytest.mark.parametrize(
    ("overrides", "day", "expected"),
    [
        ({}, dt.date(2026, 12, 14), True),
        ({}, dt.date(2026, 12, 13), False),  # before anyone checked it
        ({"closed_on": "2026-12-20"}, dt.date(2026, 12, 20), False),
        ({"closed_on": "2026-12-20"}, dt.date(2026, 12, 19), True),
        ({"deadline": "2027-01-17", "checked_on": "2027-01-10"}, dt.date(2027, 1, 17), True),
        ({"deadline": "2027-01-17", "checked_on": "2027-01-10"}, dt.date(2027, 1, 18), False),
        ({}, dt.date(2026, 12, 14) + dt.timedelta(days=submissions.STALE_AFTER_DAYS), True),
        ({}, dt.date(2026, 12, 14) + dt.timedelta(days=submissions.STALE_AFTER_DAYS + 1), False),  # never re-checked
    ],
)
def test_listed(overrides: dict[str, str], day: dt.date, expected: bool) -> None:
    assert submissions.listed(row(**overrides), day) is expected


def test_job_id_from_url() -> None:
    assert submissions.job_id("https://jobs.rbc.com/ca/en/job/R-0000194713") == "R-0000194713"
    assert submissions.job_id("https://careers.deloitte.ca/job/x/136151-en_US") == "136151"


def test_missing_file_reads_as_nothing(tmp_path: Path) -> None:
    assert submissions.load(tmp_path / "none.csv", dt.date(2026, 12, 14)) == ([], [])


@pytest.mark.parametrize(
    "bad",
    [
        'rbc,,https://x.ca/1,"Toronto, ON",,,,,,2026-12-14,',  # no title
        'rbc,t,http://x.ca/1,"Toronto, ON",,,,,,2026-12-14,',  # not https
        'rbc,t,https://x.ca/1,"Toronto, ON",,,,,,Dec 14,',  # checked_on not a date
    ],
)
def test_bad_rows_raise(tmp_path: Path, bad: str) -> None:
    with pytest.raises(ValueError):
        submissions.load(write(tmp_path, bad), dt.date(2026, 12, 14))


def test_load_and_extract(tmp_path: Path) -> None:
    boards, postings = submissions.load(write(tmp_path, ROW), dt.date(2026, 12, 15))
    assert [(b.source, b.board_token, b.job_count, b.kept_count) for b in boards] == [(Source.submission, "rbc", 1, 1)]
    [p] = keep_canadian(postings)
    fields = extract_posting(p, html_to_text(p.description_html))
    assert fields["term"] == "Summer 2027"
    assert fields["duration_options_months"] == [4]
    assert fields["is_student_role"] and fields["province"] == "ON"
    assert job_fields(p).posted_on == dt.date(2026, 12, 14)


def test_rows_close_after_the_deadline(tmp_path: Path) -> None:
    path = write(tmp_path, ROW.replace(",2026-12-14,", ",2027-01-10,"))  # re-checked Jan 10
    ledger = PostingLedger()
    for day in (dt.date(2027, 1, 17), dt.date(2027, 1, 18), dt.date(2027, 1, 19)):
        boards, postings = submissions.load(path, day)
        ledger.apply_day(day, boards, postings)
    # Still one row in the file, so the empty days count as successful fetches and the posting closes.
    [tracked] = ledger.postings.values()
    assert tracked.status is Status.closed


def test_committed_file_is_valid() -> None:
    """Every committed row parses, reads as a Canadian student role, and has a unique URL."""
    path = ROOT / "config" / "submissions.csv"
    rows = submissions.read_rows(path)
    assert len({r["url"] for r in rows}) == len(rows)
    raw = [submissions.to_raw(r) for r in rows]
    assert len(keep_canadian(raw)) == len(raw)
    for p in raw:
        assert extract_posting(p, html_to_text(p.description_html))["is_student_role"], p.title
