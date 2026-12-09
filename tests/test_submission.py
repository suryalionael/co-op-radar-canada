"""The submission check reads the issue form the way GitHub writes it and catches what CLAUDE.md forbids."""

from __future__ import annotations

import datetime as dt

import pytest

from pipeline.submission import check, comment, normalise_url, parse_form

TODAY = dt.date(2026, 12, 9)


def body(**overrides: str) -> str:
    fields = {
        "Employer": "Acme Robotics",
        "Job title": "Data Co-op (Summer 2027)",
        "Posting URL": "https://careers.acme.ca/jobs/123",
        "Location": "Toronto, ON",
        "Province or territory": "Ontario",
        "Term": "Summer 2027 (May)",
        "Duration": "4 months, 8 months",
        "Application deadline": "_No response_",
        "Where did this information come from?": "The posting itself",
        "Words from the posting": '"A 4-month co-op starting May 2027."',
        "Anything else?": "_No response_",
        "Before you submit": "- [X] The posting is open right now.\n- [X] I only filled in details the posting states.",
    } | overrides
    return "\r\n\r\n".join(f"### {k}\r\n\r\n{v}" for k, v in fields.items())


def run(overrides: dict[str, str] | None = None, known: frozenset[str] = frozenset()) -> list[str]:
    return check(parse_form(body(**(overrides or {}))), set(known), TODAY)[0]


def test_a_good_submission_passes() -> None:
    fields = parse_form(body())
    assert fields["Application deadline"] == "" and fields["Employer"] == "Acme Robotics"
    assert run() == []
    assert "passed the automatic checks" in comment([], [])


@pytest.mark.parametrize(
    "url",
    ["https://www.linkedin.com/jobs/view/1", "https://ca.indeed.com/viewjob?jk=1", "https://lnkd.in/abc",
     "https://www.glassdoor.ca/job-listing/x", "https://old.reddit.com/r/cscareerquestions"],
)  # fmt: skip
def test_blocked_sources_are_refused(url: str) -> None:
    [problem] = run({"Posting URL": url})
    assert "employer's own posting" in problem


def test_lookalike_hosts_are_not_blocked() -> None:
    assert run({"Posting URL": "https://notlinkedin.com/jobs/1"}) == []


@pytest.mark.parametrize(
    "url", ["http://careers.acme.ca/jobs/1", "careers.acme.ca/jobs/1", "https://a.ca/1 https://b.ca/2"]
)
def test_url_must_be_one_https_link(url: str) -> None:
    [problem] = run({"Posting URL": url})
    assert "https://" in problem


def test_a_posting_already_on_the_site_is_a_duplicate() -> None:
    known = {normalise_url("https://www.careers.acme.ca/jobs/123/")}
    [problem] = run(known=frozenset(known))
    assert "already on Co-op Radar" in problem


def test_deadline_format_and_past() -> None:
    assert "YYYY-MM-DD" in run({"Application deadline": "Dec 15"})[0]
    assert "already passed" in run({"Application deadline": "2026-12-01"})[0]
    assert run({"Application deadline": "2026-12-15"}) == []


def test_other_needs_an_explanation() -> None:
    [problem] = run({"Duration": "Other (explain below)"})
    assert "Duration" in problem
    assert run({"Duration": "Other (explain below)", "Anything else?": "6 months"}) == []


def test_empty_required_field_and_unticked_boxes() -> None:
    problems = run({"Employer": "_No response_", "Before you submit": "- [X] one\n- [ ] two"})
    assert any("**Employer** is empty" in p for p in problems)
    assert any("Tick both boxes" in p for p in problems)
    assert "Edit the issue" in comment(problems, [])
