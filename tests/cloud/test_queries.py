"""API SQL: every input is a parameter, and limits are capped."""

from __future__ import annotations

import datetime as dt

from cooprad.alerts import Filters
from cooprad.queries import MAX_LIMIT, postings_query


def test_no_filters_and_limit_caps() -> None:
    sql, params = postings_query(Filters(), limit=10_000)
    assert f"TOP ({MAX_LIMIT})" in sql and params == []
    assert "TOP (1)" in postings_query(Filters(), limit=-5)[0]


def test_every_filter_is_a_parameter() -> None:
    f = Filters(term="Summer 2027", province="ON", months=4, track="software", company="acme")
    sql, params = postings_query(f, since=dt.date(2026, 12, 1))
    assert params == ["%;Summer 2027;%", "%;ON;%", 4, "%;4;%", "software", "acme", dt.date(2026, 12, 1)]
    assert sql.count("?") == len(params)
    for value in ("Summer 2027", "acme", "software"):
        assert value not in sql  # nothing pasted into the SQL text
    assert "REMOTE_CA" in sql and "first_seen > ?" in sql


def test_json_safe_values() -> None:
    import decimal

    from cooprad.db import json_safe

    assert json_safe(dt.date(2026, 12, 1)) == "2026-12-01"
    assert json_safe(decimal.Decimal("4.0")) == 4.0 and json_safe("x") == "x"
