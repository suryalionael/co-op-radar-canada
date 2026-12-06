"""Pay read from the posting's own words. Examples are phrased like real Canadian postings."""

from __future__ import annotations

import pytest

from pipeline.extract.pay import extract_pay


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("The pay range for this role is between $55-70 CAD / hour", (55, 70, "hour", "CAD")),
        ("$23.33 - $35.18 (Currency i.e. “CDN”) per hour", (23.33, 35.18, "hour", "CAD")),
        ("Compensation: CAD $30-50/hour", (30, 50, "hour", "CAD")),
        ("$20 - $30/Hr (CAD)", (20, 30, "hour", "CAD")),
        ("The applicable hourly pay range is $35 - $55 per hour. Final rate in the offer.", (35, 55, "hour", None)),
        ("Expected base pay in the Montreal area is $34-$36/hour CAD.", (34, 36, "hour", "CAD")),
        ("Salary: $70,000 – $85,000 per year", (70000, 85000, "year", None)),
        ("The annual salary range is $65k-$80k.", (65000, 80000, "year", None)),
        ("This internship pays $28 per hour.", (28, 28, "hour", None)),
        ("$4,500 - $6,000 per month", (4500, 6000, "month", None)),
    ],
)
def test_stated_pay(text: str, expected: tuple[float, float, str, str | None]) -> None:
    pay = extract_pay(text)
    assert pay is not None
    assert (pay.min, pay.max, pay.period, pay.currency) == expected
    assert pay.evidence in text


def test_canada_range_wins_over_us_range() -> None:
    text = (
        "The US hourly range for this role is: $40-$52 USD and the Canada hourly range for this role is: "
        "$41-$53 CAD in addition to perks."
    )
    pay = extract_pay(text)
    assert pay is not None and (pay.min, pay.max, pay.currency) == (41, 53, "CAD")


@pytest.mark.parametrize(
    "text",
    [
        "The US pay range for this role is $60 USD per hour.",  # US pay is not Canadian pay
        "We offer $5-10 per hour.",  # implausible: probably not the wage
        "We raised $50 million in Series B funding.",
        "You'll get a $500 learning budget every year.",  # no range and not a wage
        "No money talk here.",
        "",
    ],
)
def test_no_pay(text: str) -> None:
    assert extract_pay(text) is None


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Interns earn from $24/hr - $70/hr including variable pay.", (24, 70, "hour", None)),
        ("The salary for this position is CA$6000 - CA$7500 monthly.", (6000, 7500, "month", "CAD")),
        ("Hourly Pay Range$52—$52 CAD", (52, 52, "hour", "CAD")),
        ("a background check.\nHourly Rate\n $24 — $36 CAD", (24, 36, "hour", "CAD")),  # Greenhouse pay block
    ],
)
def test_more_layouts(text: str, expected: tuple[float, float, str, str | None]) -> None:
    pay = extract_pay(text)
    assert pay is not None and (pay.min, pay.max, pay.period, pay.currency) == expected
