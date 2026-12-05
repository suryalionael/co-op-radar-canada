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


def test_paused_database_is_retried_then_gives_up() -> None:
    from cooprad.db import connect_with_retry

    waits: list[float] = []
    calls = {"n": 0}

    def flaky() -> str:
        calls["n"] += 1
        if calls["n"] < 3:
            raise RuntimeError("[42000] Database 'radar' on server is not currently available. (40613)")
        return "conn"

    assert connect_with_retry(flaky, sleep=waits.append) == "conn" and len(waits) == 2

    def other() -> str:
        raise RuntimeError("Login failed for user (18456)")

    import pytest

    with pytest.raises(RuntimeError, match="18456"):
        connect_with_retry(other, sleep=waits.append)  # not a pause: fail at once

    def always_paused() -> str:
        raise RuntimeError("not currently available (40613)")

    with pytest.raises(RuntimeError):
        connect_with_retry(always_paused, attempts=3, sleep=lambda s: None)
