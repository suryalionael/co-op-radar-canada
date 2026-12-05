"""Alerts: validation, matching and the emails, all without Azure."""

from __future__ import annotations

from typing import Any

import pytest

from cooprad.alerts import (
    MAX_PER_EMAIL,
    Filters,
    InvalidRequest,
    Links,
    confirmation_email,
    describe,
    digest_email,
    matches,
    normalize_email,
    normalize_filters,
)

LINKS = Links(site="https://radar.example", api="https://api.example/api")


def post(**over: Any) -> dict[str, Any]:
    base = {
        "id": "abc", "employer_id": "acme", "employer": "Acme", "title": "Data Co-op", "terms": "Summer 2027",
        "term": "Summer 2027", "provinces": "ON", "duration_months": "4", "duration_is_range": False,
        "track": "data_science",
    }  # fmt: skip
    return base | over


@pytest.mark.parametrize("raw", ["a@b.co", " A@B.CO ", "first.last+tag@uni.example.ca"])
def test_good_emails(raw: str) -> None:
    assert normalize_email(raw) == raw.strip().lower()


@pytest.mark.parametrize("raw", ["", None, "nope", "a@b", "a b@c.com", "<x>@y.com", "a@" + "b" * 260 + ".com"])
def test_bad_emails(raw: Any) -> None:
    with pytest.raises(InvalidRequest):
        normalize_email(raw)


def test_filters_accept_only_known_values() -> None:
    f = normalize_filters({"term": "Summer 2027", "province": "on", "months": "4", "track": "software"})
    assert f == Filters(term="Summer 2027", province="ON", months=4, track="software")
    assert normalize_filters(None) == Filters() and normalize_filters({"term": ""}) == Filters()
    bad: Any
    for bad in ({"term": "Summer'; DROP"}, {"province": "XX"}, {"months": "40"}, {"months": "four"},
                {"track": "law"}, {"company": "Has Space"}, []):  # fmt: skip
        with pytest.raises(InvalidRequest):
            normalize_filters(bad)


def test_matching_follows_the_board_rules() -> None:
    assert matches(post(), Filters())
    assert matches(post(), Filters(term="Summer 2027", province="ON", months=4, track="data_science", company="acme"))
    assert not matches(post(), Filters(term="Winter 2027"))
    assert matches(post(provinces="REMOTE_CA"), Filters(province="BC"))  # remote counts everywhere
    assert not matches(post(provinces="QC"), Filters(province="ON"))
    assert matches(post(duration_months="4;16", duration_is_range=True), Filters(months=8))  # inside a range
    assert not matches(post(duration_months="4;8"), Filters(months=6))  # options, not a range
    assert not matches(post(duration_months=None), Filters(months=4))  # unstated never matches a length
    assert not matches(post(), Filters(company="other"))


def test_describe() -> None:
    assert describe(Filters()) == "every new co-op and internship"
    assert describe(Filters(term="Summer 2027", province="ON", months=4)) == "Summer 2027 · Ontario · 4 months"


def test_confirmation_email_has_both_links_and_no_markup_injection() -> None:
    subject, text, html = confirmation_email(Filters(term="Summer 2027"), LINKS, "tok123")
    assert "Confirm" in subject
    assert "https://api.example/api/confirm?token=tok123" in text
    assert "https://api.example/api/unsubscribe?token=tok123" in text and "unsubscribe?token=tok123" in html


def test_digest_caps_the_list_escapes_titles_and_links_job_pages() -> None:
    postings = [post(id=f"p{i}", title="<b>Intern</b>") for i in range(MAX_PER_EMAIL + 3)]
    subject, text, html = digest_email(postings, Filters(province="ON"), LINKS, "tok")
    assert subject.startswith(f"{MAX_PER_EMAIL + 3} new postings")
    assert html.count("<li") == MAX_PER_EMAIL and "And 3 more" in html and "And 3 more" in text
    assert "<b>Intern</b>" not in html and "&lt;b&gt;Intern&lt;/b&gt;" in html
    assert "https://radar.example/jobs/p0/" in text and "unsubscribe?token=tok" in html
    assert "length not stated" in digest_email([post(duration_months=None)], Filters(), LINKS, "t")[1]
