import datetime as dt
from pathlib import Path

import pytest

from pipeline.extract import extract_posting
from pipeline.models import Source
from pipeline.postings import PostingLedger
from pipeline.sources import job_fields, submissions

HEADER = "employer_id,url,title,location,posted,until,added,note\n"
ROWS = (
    "rbc,https://jobs.rbc.com/ca/en/job/R-1/a,2027 Summer Business Analyst (4 months),Canada,,,2026-12-15,link\n"
    "scotiabank,https://jobs.scotiabank.com/job/b/2/,Wealth Management - Data Analytics Internship/Co-op - Summer 2027,"
    '"Toronto, ON, CA",2026-12-10,2026-12-20,2026-12-15,\n'
)


def write(tmp_path: Path, body: str) -> Path:
    path = tmp_path / "submissions.csv"
    path.write_text(HEADER + body, encoding="utf-8")
    return path


def test_rows_become_postings_one_board_per_employer(tmp_path: Path) -> None:
    boards, postings = submissions.load(write(tmp_path, ROWS), dt.date(2026, 12, 15))
    assert [(b.board_token, b.job_count, b.kept_count) for b in boards] == [("rbc", 1, 1), ("scotiabank", 1, 1)]
    scotia = next(p for p in postings if p.employer_id == "scotiabank")
    assert scotia.source is Source.submission
    assert scotia.location_raw == "Toronto, ON, CA"
    assert job_fields(scotia).posted_on == dt.date(2026, 12, 10)


def test_a_reviewed_submission_is_a_student_role(tmp_path: Path) -> None:
    _, postings = submissions.load(write(tmp_path, ROWS), dt.date(2026, 12, 15))
    rbc = next(p for p in postings if p.employer_id == "rbc")
    # The title alone does not say intern or co-op; the reviewed row does.
    fields = extract_posting(rbc, "")
    assert fields["is_student_role"]
    assert fields["terms"] == ["Summer 2027"]


def test_a_row_past_its_until_date_closes(tmp_path: Path) -> None:
    path = write(tmp_path, ROWS)
    ledger = PostingLedger()
    for day in (dt.date(2026, 12, 15), dt.date(2026, 12, 21), dt.date(2026, 12, 22), dt.date(2026, 12, 23)):
        boards, postings = submissions.load(path, day)
        ledger.apply_day(day, boards, postings)
    status = {t.latest.employer_id: t.status for t in ledger.postings.values()}
    assert status == {"rbc": "open", "scotiabank": "closed"}


@pytest.mark.parametrize(
    ("body", "problem"),
    [
        ("rbc,http://jobs.rbc.com/x,T,Canada,,,2026-12-15,\n", "must start with https://"),
        ("rbc,https://a/x,T,,,,2026-12-15,\n", "location is empty"),
        ("rbc,https://a/x,T,Canada,15 Dec,,2026-12-15,\n", "posted is not a YYYY-MM-DD date"),
        ("rbc,https://a/x,T,Canada,,,2026-12-15,\nrbc,https://a/x,U,Canada,,,2026-12-15,\n", "listed twice"),
    ],
)
def test_bad_rows_are_refused(tmp_path: Path, body: str, problem: str) -> None:
    with pytest.raises(ValueError, match=problem):
        submissions.load(write(tmp_path, body), dt.date(2026, 12, 15))


def test_wrong_header_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "submissions.csv"
    path.write_text("url,title\n", encoding="utf-8")
    with pytest.raises(ValueError, match="columns must be"):
        submissions.load(path, dt.date(2026, 12, 15))


def test_the_real_file_is_valid() -> None:
    path = Path(__file__).resolve().parent.parent / "config" / "submissions.csv"
    assert submissions.check(submissions.read_rows(path)) == []
