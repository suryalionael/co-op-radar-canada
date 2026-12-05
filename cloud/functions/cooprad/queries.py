"""SQL for the public API and the digest. Every value is a parameter; no input is pasted into SQL."""

from __future__ import annotations

import datetime as dt
from typing import Any

from cooprad.alerts import Filters

MAX_LIMIT = 200
POSTING_COLUMNS = (
    "id, employer_id, employer, title, url, location_raw, province, provinces, remote, term, terms, "
    "duration_months, duration_min_months, duration_max_months, duration_is_range, duration_status, "
    "track, first_seen"
)


def postings_query(f: Filters, limit: int = 50, since: dt.date | None = None) -> tuple[str, list[Any]]:
    """Open student postings matching the filters, newest first. `since` keeps only postings first
    seen after that day (for digests)."""
    where: list[str] = ["1 = 1"]
    params: list[Any] = []
    if f.term:
        where.append("(';' + terms + ';') LIKE ?")
        params.append(f"%;{f.term};%")
    if f.province:  # remote anywhere in Canada counts for every province
        where.append("((';' + provinces + ';') LIKE ? OR (';' + provinces + ';') LIKE '%;REMOTE_CA;%')")
        params.append(f"%;{f.province};%")
    if f.months is not None:
        where.append(
            "((duration_is_range = 1 AND ? BETWEEN duration_min_months AND duration_max_months)"
            " OR (duration_is_range = 0 AND (';' + duration_months + ';') LIKE ?))"
        )
        params += [f.months, f"%;{f.months};%"]
    if f.track:
        where.append("track = ?")
        params.append(f.track)
    if f.company:
        where.append("employer_id = ?")
        params.append(f.company)
    if since is not None:
        where.append("first_seen > ?")
        params.append(since)
    top = max(1, min(int(limit), MAX_LIMIT))
    sql = (
        f"SELECT TOP ({top}) {POSTING_COLUMNS} FROM radar.v_open_student_postings "
        f"WHERE {' AND '.join(where)} ORDER BY first_seen DESC, id"
    )
    return sql, params


COMPANIES_SQL = (
    "SELECT c.id, c.name, c.sector, c.hiring_months, c.website, c.careers_url, "
    "(SELECT COUNT(*) FROM radar.v_open_student_postings p WHERE p.employer_id = c.id) AS open_count "
    "FROM radar.companies c WHERE c.show_on_site = 1 ORDER BY open_count DESC, c.name"
)

STATS_SQL = {
    "by_term": "SELECT term AS name, COUNT(*) AS n FROM radar.v_open_student_postings "
    "WHERE term IS NOT NULL GROUP BY term ORDER BY n DESC",
    "by_province": "SELECT province AS name, COUNT(*) AS n FROM radar.v_open_student_postings "
    "GROUP BY province ORDER BY n DESC",
    "by_track": "SELECT track AS name, COUNT(*) AS n FROM radar.v_open_student_postings GROUP BY track ORDER BY n DESC",
    "weekly_new": "SELECT TOP (26) week_start AS name, new_postings AS n FROM radar.v_weekly_new_postings "
    "ORDER BY week_start DESC",
    "last_load": "SELECT TOP (1) CONVERT(NVARCHAR(30), loaded_at, 126) AS name, postings AS n FROM radar.load_runs "
    "ORDER BY id DESC",
}
