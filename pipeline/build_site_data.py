"""Turn the processed Parquet files into the small JSON files the site loads.

Reads data/processed/*.parquet with DuckDB and writes site/public/data/:

    postings.json   open student postings in Canada, newest first
    programs.json   program-watch status and the change history
    meta.json       data date per source, counts, and the site's coverage numbers
    companies.json  every tracked company with its open count and hiring window

Output depends only on the data (no "generated at" clock time), so a day with
no new data produces identical files and no deploy. (Company badges use today's date,
so they can change when a hiring window comes near.)

If there is no processed data yet, the files are written empty and the site
says so. The site never ships sample postings.
"""

from __future__ import annotations

import datetime as dt
import json
import re
import statistics
from pathlib import Path
from typing import Any

import duckdb

from pipeline.calendar_feed import programs_ics, windows_ics
from pipeline.companies import load_companies, parse_hiring_months
from pipeline.hiring_window import badge, hiring_window, researched_window
from pipeline.sanitize import sanitize_description
from pipeline.sources import workday
from pipeline.storage import read_description

ROOT = Path(__file__).resolve().parent.parent
PROCESSED = ROOT / "data" / "processed"
SITE_DATA = ROOT / "site" / "public" / "data"
COMPANIES = ROOT / "config" / "companies.csv"
DESCRIPTIONS = ROOT / "site" / "content" / "descriptions"
RUN_LOG = ROOT / "data" / "run_log.jsonl"
SITE_URL = "https://co-op-radar-canada.vercel.app"

POSTING_FIELDS = [
    "id",
    "source",
    "employer_id",
    "title",
    "url",
    "location_raw",
    "province",
    "provinces",
    "remote",
    "term",
    "terms",
    "term_status",
    "flag_term_in_past",
    "term_year",
    "term_start",
    "term_end",
    "duration_options_months",
    "duration_is_range",
    "duration_status",
    "track",
    "first_seen",
    "last_seen",
    "evidence",
    "pay_min",
    "pay_max",
    "pay_period",
    "pay_currency",
    "work_auth",
    "existing_vacancy",
    "ai_screening",
    "skills",
]
FACT_FIELDS = ["pay_min", "pay_max", "pay_period", "pay_currency", "work_auth", "existing_vacancy", "ai_screening"]
EVIDENCE_KEYS = (
    "term", "term_context", "term_dates", "term_ambiguous", "duration", "duration_context",
    "pay", "pay_context", "work_auth", "vacancy", "ai_screening",
)  # fmt: skip

DEFAULTS = {  # columns added after the first processed files
    "duration_is_range": "FALSE",
    "term_status": "NULL",
    "flag_term_in_past": "FALSE",
    "term_year": "NULL",
    **dict.fromkeys(FACT_FIELDS, "NULL"),
    "skills": "CAST([] AS VARCHAR[])",
}


def _rows(con: duckdb.DuckDBPyConnection, sql: str) -> list[dict[str, Any]]:
    result = con.execute(sql)
    columns = [d[0] for d in result.description]
    return [dict(zip(columns, row, strict=True)) for row in result.fetchall()]


def _jsonable(value: Any) -> Any:
    if hasattr(value, "isoformat"):
        return value.isoformat()
    if isinstance(value, list):
        return [_jsonable(v) for v in value]
    return value


def last_fetch_days(run_log: Path) -> dict[str, str | None]:
    """The latest day each fetch command ran, from data/run_log.jsonl."""
    days: dict[str, str | None] = {"postings": None, "programs": None}
    if not run_log.exists():
        return days
    for line in run_log.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        entry = json.loads(line)
        key = {"fetch-postings": "postings", "fetch-programs": "programs"}.get(entry.get("command", ""))
        if key and entry.get("day"):
            days[key] = max(days[key] or "", entry["day"])
    return days


def build_postings(con: duckdb.DuckDBPyConnection, processed: Path, employers: dict[str, dict[str, Any]]) -> list[Any]:
    path = processed / "postings.parquet"
    if not path.exists():
        return []
    columns = {row["column_name"] for row in _rows(con, f"DESCRIBE SELECT * FROM read_parquet('{path.as_posix()}')")}
    # A Parquet file written before a column existed still builds; the column reads as its default.
    fields = [f if f in columns else f"{DEFAULTS[f]} AS {f}" for f in POSTING_FIELDS]
    rows = _rows(
        con,
        f"""
        SELECT {", ".join(fields)}
        FROM read_parquet('{path.as_posix()}')
        WHERE in_canada AND is_student_role AND status = 'open'
        ORDER BY first_seen DESC, id
        """,
    )
    out = []
    for row in rows:
        evidence = json.loads(row.pop("evidence") or "{}")
        employer = employers.get(row["employer_id"], {})
        out.append(
            {k: _jsonable(v) for k, v in row.items()}
            | {
                "employer": employer.get("name", row["employer_id"]),
                "sector": employer.get("sector"),
                "evidence": {k: evidence[k] for k in EVIDENCE_KEYS if k in evidence},
            }
        )
    return out


def open_posting_hashes(con: duckdb.DuckDBPyConnection, processed: Path) -> list[dict[str, Any]]:
    """id and description hash of every posting the site lists."""
    path = processed / "postings.parquet"
    if not path.exists():
        return []
    return _rows(
        con,
        f"""
        SELECT id, description_hash
        FROM read_parquet('{path.as_posix()}')
        WHERE in_canada AND is_student_role AND status = 'open'
          AND source <> 'workday'  -- ADR 0012: facts and evidence only, never the full text
        ORDER BY id
        """,
    )


def write_descriptions(rows: list[dict[str, Any]], data_root: Path, out_dir: Path) -> int:
    """Write each open posting's cleaned description to out_dir/<id>.html; return how many files exist.

    A file is rewritten only when its text changed, and files for postings that are no longer
    listed are deleted, so git history grows only by new and edited postings (ADR 0002). A posting
    whose description was never stored is skipped: its page shows the facts without the text.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    keep: set[str] = set()
    for row in rows:
        text = sanitize_description(read_description(data_root, row["description_hash"]))
        if not text:
            continue
        keep.add(f"{row['id']}.html")
        path = out_dir / f"{row['id']}.html"
        if not path.exists() or path.read_text(encoding="utf-8") != text:
            path.write_text(text, encoding="utf-8")
    for stale in out_dir.glob("*.html"):
        if stale.name not in keep:
            stale.unlink()
    return len(keep)


def build_programs(con: duckdb.DuckDBPyConnection, processed: Path) -> dict[str, list[Any]]:
    watch_path, changes_path = processed / "program_watch.parquet", processed / "program_changes.parquet"
    programs = []
    if watch_path.exists():
        programs = _rows(
            con,
            f"""
            SELECT program_id, employer_id, name, url, last_checked, last_fetch_ok,
                   last_hash IS NOT NULL AS ever_read, last_changed,
                   change_excerpt, expected_open, expected_open_src
            FROM read_parquet('{watch_path.as_posix()}')
            ORDER BY last_changed DESC NULLS LAST, name
            """,
        )
    changes = []
    if changes_path.exists():
        changes = _rows(
            con,
            f"""
            SELECT program_id, changed_on, change_excerpt, kind
            FROM read_parquet('{changes_path.as_posix()}')
            ORDER BY changed_on DESC, program_id
            LIMIT 200
            """,
        )
    return {
        "programs": [{k: _jsonable(v) for k, v in p.items()} for p in programs],
        "changes": [{k: _jsonable(v) for k, v in c.items()} for c in changes],
    }


BOARD_URLS = {
    "greenhouse": "https://job-boards.greenhouse.io/{}",
    "lever": "https://jobs.lever.co/{}",
    "ashby": "https://jobs.ashbyhq.com/{}",
}
BADGE_ORDER = {"open": 0, "soon": 1, "quiet": 2}


def student_first_seen(con: duckdb.DuckDBPyConnection, processed: Path) -> dict[str, list[dt.date]]:
    """First-seen dates of every Canadian student posting, open or closed, by employer.

    The first day an employer's board was read finds its whole backlog at once, so
    that day says when we started looking, not when the employer posted. It is dropped.
    """
    path = processed / "postings.parquet"
    if not path.exists():
        return {}
    dates: dict[str, list[dt.date]] = {}
    sql = f"SELECT employer_id, first_seen FROM read_parquet('{path.as_posix()}') WHERE in_canada AND is_student_role"
    for row in _rows(con, sql):
        dates.setdefault(row["employer_id"], []).append(row["first_seen"])
    return {eid: [d for d in ds if d != min(ds)] for eid, ds in dates.items()}


_TITLE_NOISE = re.compile(
    r"\b(?:winter|spring|summer|fall|autumn|20\d\d|\d{1,2}\s*-?\s*(?:months?|mos?)|term|session)\b", re.I
)
MIN_CLOSED_FOR_TYPICAL = 3


def normalise_title(title: str) -> str:
    """A posting title without its term, year and length, so next season's copy of a role matches it."""
    return " ".join(re.findall(r"[a-z0-9+#]+", _TITLE_NOISE.sub(" ", title.casefold())))


def posting_history(
    con: duckdb.DuckDBPyConnection, processed: Path
) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, int]]]:
    """Two signals from every Canadian student posting ever seen, open or closed.

    - reposts: for each open posting, how many earlier postings at the same company had the same
      title (without term, year and length), and the first day one appeared.
    - typical days open: per company, the median days a closed posting stayed up, from at least
      MIN_CLOSED_FOR_TYPICAL postings. Postings found on the day a board was first read are left
      out, because we don't know when they really went up.
    """
    path = processed / "postings.parquet"
    if not path.exists():
        return {}, {}
    rows = _rows(
        con,
        f"""SELECT id, employer_id, title, first_seen, last_seen, status FROM read_parquet('{path.as_posix()}')
        WHERE in_canada AND is_student_role ORDER BY first_seen, id""",
    )
    first_read: dict[str, dt.date] = {}
    by_title: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for r in rows:
        first_read[r["employer_id"]] = min(first_read.get(r["employer_id"], r["first_seen"]), r["first_seen"])
        by_title.setdefault((r["employer_id"], normalise_title(r["title"])), []).append(r)

    reposts: dict[str, dict[str, Any]] = {}
    for group in by_title.values():
        for r in group:
            if r["status"] != "open":
                continue
            earlier = [g for g in group if g["first_seen"] < r["first_seen"]]
            if earlier:
                reposts[r["id"]] = {"count": len(earlier), "since": earlier[0]["first_seen"].isoformat()}

    spans: dict[str, list[int]] = {}
    for r in rows:
        if r["status"] == "closed" and r["first_seen"] != first_read[r["employer_id"]]:
            spans.setdefault(r["employer_id"], []).append((r["last_seen"] - r["first_seen"]).days + 1)
    typical = {
        eid: {"days": round(statistics.median(days)), "closed": len(days)}
        for eid, days in spans.items()
        if len(days) >= MIN_CLOSED_FOR_TYPICAL
    }
    return reposts, typical


MIN_FOR_MEDIAN = 3
MIN_FOR_QUARTILES = 5
HOURS_PER_YEAR = 2080  # 40 hours a week, 52 weeks: how a stated weekly, monthly or yearly wage becomes hourly
TO_HOURLY = {"hour": 1.0, "week": 1 / 40, "month": 12 / HOURS_PER_YEAR, "year": 1 / HOURS_PER_YEAR}
TOP_EMPLOYERS = 20
TOP_SKILLS = 15
STATS_COLUMNS = {  # read for the stats when the column exists; older files get the default
    "remote": "'unknown'",
    "term_status": "NULL",
    "duration_is_range": "FALSE",
    "skills": "CAST([] AS VARCHAR[])",
}


def _count(values: list[Any]) -> list[dict[str, Any]]:
    counts: dict[Any, int] = {}
    for v in values:
        counts[v] = counts.get(v, 0) + 1
    return [{"key": k, "n": n} for k, n in sorted(counts.items(), key=lambda kv: (-kv[1], str(kv[0])))]


def build_stats(con: duckdb.DuckDBPyConnection, processed: Path, names: dict[str, str]) -> dict[str, Any]:
    """The season so far, from every Canadian student posting seen at a company shown on the site.

    Every number is a count or a median of what the postings say; a median needs MIN_FOR_MEDIAN
    postings. New postings per week leave out the day each board was first read (its backlog).
    """
    path = processed / "postings.parquet"
    if not path.exists():
        return {"since": None, "postings": 0}
    columns = {row["column_name"] for row in _rows(con, f"DESCRIBE SELECT * FROM read_parquet('{path.as_posix()}')")}
    facts = ", ".join(f if f in columns else f"NULL AS {f}" for f in FACT_FIELDS)
    facts += "".join(f", {c}" if c in columns else f", {d} AS {c}" for c, d in STATS_COLUMNS.items())
    rows = [
        r
        for r in _rows(
            con,
            f"""SELECT id, employer_id, first_seen, status, terms, provinces, duration_options_months, track, {facts}
            FROM read_parquet('{path.as_posix()}') WHERE in_canada AND is_student_role ORDER BY first_seen, id""",
        )
        if r["employer_id"] in names
    ]
    if not rows:
        return {"since": None, "postings": 0}
    first_read: dict[str, dt.date] = {}
    for r in rows:
        first_read.setdefault(r["employer_id"], r["first_seen"])  # rows are in first_seen order
    weeks: dict[dt.date, int] = {}
    for r in rows:
        if r["first_seen"] != first_read[r["employer_id"]]:
            monday = r["first_seen"] - dt.timedelta(days=r["first_seen"].weekday())
            weeks[monday] = weeks.get(monday, 0) + 1

    hourly: dict[str, list[float]] = {}
    for r in rows:
        if r["pay_period"] == "hour" and r["pay_min"] is not None and r["pay_currency"] in ("CAD", None):
            hourly.setdefault(r["track"], []).append((r["pay_min"] + r["pay_max"]) / 2)
    pay_by_track = [
        {"key": track, "median": round(statistics.median(v), 2), "n": len(v)}
        for track, v in sorted(hourly.items(), key=lambda kv: -len(kv[1]))
        if len(v) >= MIN_FOR_MEDIAN
    ]
    all_hourly = [v for vs in hourly.values() for v in vs]
    employers = _count([r["employer_id"] for r in rows])[:10]
    return {
        "since": rows[0]["first_seen"].isoformat(),
        "postings": len(rows),
        "open": sum(r["status"] == "open" for r in rows),
        "weekly": [{"week": w.isoformat(), "n": n} for w, n in sorted(weeks.items())],
        "terms": _count([t for r in rows for t in (r["terms"] or [])]),
        "lengths": _count([_jsonable(m) for r in rows for m in (r["duration_options_months"] or [])]),
        "length_stated": sum(bool(r["duration_options_months"]) for r in rows),
        "provinces": _count([p for r in rows for p in (r["provinces"] or [])]),
        "tracks": _count([r["track"] for r in rows]),
        "pay_stated": sum(r["pay_min"] is not None for r in rows),
        "pay_hourly_median": round(statistics.median(all_hourly), 2) if len(all_hourly) >= MIN_FOR_MEDIAN else None,
        "pay_hourly_n": len(all_hourly),
        "pay_by_track": pay_by_track,
        "work_auth": _count([r["work_auth"] for r in rows if r["work_auth"]]),
        "existing_vacancy": _count([r["existing_vacancy"] for r in rows if r["existing_vacancy"] is not None]),
        "ai_screening": _count([r["ai_screening"] for r in rows if r["ai_screening"] is not None]),
        "top_companies": [{"key": e["key"], "name": names[e["key"]], "n": e["n"]} for e in employers],
    } | analytics_stats(rows, names, first_read)


def _share(n: int, of: int) -> dict[str, Any]:
    return {"n": n, "of": of, "share": round(n / of, 3) if of else None}


def hourly_pay(row: dict[str, Any]) -> float | None:
    """The midpoint of a stated Canadian (or unmarked) wage, as an hourly rate; None if there is none."""
    factor = TO_HOURLY.get(row["pay_period"] or "")
    if row["pay_min"] is None or factor is None or row["pay_currency"] not in ("CAD", None):
        return None
    high = row["pay_max"] if row["pay_max"] is not None else row["pay_min"]
    return float((row["pay_min"] + high) / 2 * factor)


def _distribution(key: str, values: list[float]) -> dict[str, Any]:
    """min, quartiles and max; quartiles need MIN_FOR_QUARTILES values, else only n, min and max are given."""
    out: dict[str, Any] = {"key": key, "n": len(values), "min": None, "p25": None, "median": None, "p75": None,
                           "max": None}  # fmt: skip
    if values:
        out |= {"min": round(min(values), 2), "max": round(max(values), 2)}
    if len(values) >= MIN_FOR_QUARTILES:
        p25, median, p75 = statistics.quantiles(values, n=4, method="inclusive")
        out |= {"p25": round(p25, 2), "median": round(median, 2), "p75": round(p75, 2)}
    return out


def duration_label(options: list[float] | None, is_range: bool) -> str:
    """How a posting states its length: "4", "4|8" (either), "4-16" (a range) or "not_stated"."""
    if not options:
        return "not_stated"
    text = [f"{m:g}" for m in options]
    return f"{text[0]}-{text[-1]}" if is_range else "|".join(text)


def analytics_stats(
    rows: list[dict[str, Any]], names: dict[str, str], first_read: dict[str, dt.date]
) -> dict[str, Any]:
    """Stats for the analytics views, documented in docs/analytics.md. Same postings as build_stats."""
    total = len(rows)
    weekly_by_track: dict[tuple[dt.date, str], int] = {}
    for r in rows:
        if r["first_seen"] != first_read[r["employer_id"]]:
            monday = r["first_seen"] - dt.timedelta(days=r["first_seen"].weekday())
            weekly_by_track[(monday, r["track"])] = weekly_by_track.get((monday, r["track"]), 0) + 1

    hourly: dict[str, list[float]] = {}
    for r in rows:
        rate = hourly_pay(r)
        if rate is not None:
            hourly.setdefault(r["track"], []).append(rate)
    pay_distribution = [_distribution(t, v) for t, v in sorted(hourly.items(), key=lambda kv: (-len(kv[1]), kv[0]))]
    pay_distribution.append(_distribution("all", [v for vs in hourly.values() for v in vs]))

    by_employer = _count([r["employer_id"] for r in rows])
    top = by_employer[:TOP_EMPLOYERS]

    by_track: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        by_track.setdefault(r["track"], []).append(r)
    skills_by_track = {
        track: [
            {"key": c["key"], "n": c["n"], "share": round(c["n"] / len(group), 3)}
            for c in _count([sk for r in group for sk in (r["skills"] or [])])[:TOP_SKILLS]
        ]
        for track, group in sorted(by_track.items())
    }
    return {
        "weekly_by_track": [
            {"week": w.isoformat(), "track": t, "n": n} for (w, t), n in sorted(weekly_by_track.items())
        ],
        "pay_hourly_distribution": pay_distribution,
        "stated_share": {
            "term": _share(sum(r["term_status"] == "stated" for r in rows), total),
            "term_inferred": _share(sum(r["term_status"] == "inferred" for r in rows), total),
            "length": _share(sum(bool(r["duration_options_months"]) for r in rows), total),
            "pay": _share(sum(r["pay_min"] is not None for r in rows), total),
        },
        "remote": _count([r["remote"] for r in rows]),
        "durations": _count([duration_label(r["duration_options_months"], r["duration_is_range"]) for r in rows]),
        "work_auth_not_stated": sum(not r["work_auth"] for r in rows),
        "top_employers": [
            {"key": e["key"], "name": names[e["key"]], "n": e["n"], "share": round(e["n"] / total, 3)} for e in top
        ],
        "top_employers_share": _share(sum(e["n"] for e in top), total) | {"top": TOP_EMPLOYERS},
        "skills": _count([sk for r in rows for sk in (r["skills"] or [])])[:30],
        "skills_by_track": skills_by_track,
    }


def _basis(n_postings: int, n_opens: int, span: str) -> str:
    """ "from 6 postings, 2025–2026", plus program opening dates when there are any."""
    parts = [f"{n_postings} posting{'s' * (n_postings != 1)}"] if n_postings else []
    parts += [f"{n_opens} program opening date{'s' * (n_opens != 1)}"] if n_opens else []
    return f"from {' and '.join(parts)}, {span}" if parts else ""


def build_companies(
    companies: list[dict[str, str]],
    postings: list[Any],
    programs: list[Any],
    dates: dict[str, list[dt.date]],
    today: dt.date,
    typical: dict[str, dict[str, int]] | None = None,
) -> list[Any]:
    """One record per company row (already filtered to show = yes), with its open postings and calendar."""
    open_ids: dict[str, list[str]] = {}
    for p in postings:
        open_ids.setdefault(p["employer_id"], []).append(p["id"])
    by_employer: dict[str, list[Any]] = {}
    for p in sorted(programs, key=lambda p: p["program_id"]):
        by_employer.setdefault(p["employer_id"], []).append(p)
    out = []
    for c in companies:
        eid, progs = c["id"], by_employer.get(c["id"], [])
        posting_dates = list(dates.get(eid, []))
        opens = [dt.date.fromisoformat(str(p["expected_open"])) for p in progs if p.get("expected_open")]
        company_dates = posting_dates + opens
        researched = parse_hiring_months(c["hiring_months"])  # the sheet was validated, so this parses
        window = researched_window(researched) if researched else hiring_window(company_dates)
        ids = open_ids.get(eid, [])
        years = sorted({d.year for d in company_dates})
        span = f"{years[0]}" if years and years[0] == years[-1] else f"{years[0]}–{years[-1]}" if years else ""
        out.append(
            {
                "slug": eid,
                "name": c["name"],
                "sector": c["sector"] or None,
                "board_url": workday.board_url(c["board_token"])
                if c["board_type"] == "workday"
                else BOARD_URLS[c["board_type"]].format(c["board_token"])
                if c["board_type"] in BOARD_URLS
                else None,
                "open_count": len(ids),
                "posting_ids": ids,
                "program_ids": [p["program_id"] for p in progs],
                "window": window,
                "basis": "Researched" if researched else _basis(len(posting_dates), len(opens), span),
                "website": c["website"],
                "careers_url": c["careers_url"],
                "hiring_note": c["hiring_note"],
                "hiring_source": c["hiring_source"],
                "badge": badge(window, len(ids), today),
                "typical_open": (typical or {}).get(eid),  # {"days", "closed"}, or None
            }
        )
    return sorted(out, key=lambda c: (BADGE_ORDER[c["badge"]], -c["open_count"], c["name"].casefold()))


def build(
    processed: Path = PROCESSED,
    out_dir: Path = SITE_DATA,
    companies_path: Path = COMPANIES,
    run_log: Path = RUN_LOG,
    today: dt.date | None = None,
    data_root: Path | None = None,
    descriptions_dir: Path = DESCRIPTIONS,
) -> dict[str, Any]:
    # A company that is hidden (show = no) or no longer in the list takes its postings with it.
    rows = [c for c in load_companies(companies_path) if c["show"] == "yes"]
    shown = {c["id"] for c in rows}
    con = duckdb.connect()
    postings = [
        p
        for p in build_postings(
            con, processed, {c["id"]: {"name": c["name"], "sector": c["sector"] or None} for c in rows}
        )
        if p["employer_id"] in shown
    ]
    programs = build_programs(con, processed)
    days = last_fetch_days(run_log)
    reposts, typical = posting_history(con, processed)
    for p in postings:
        p["reposts"] = reposts.get(p["id"])
    companies = build_companies(
        rows, postings, programs["programs"], student_first_seen(con, processed), today or dt.date.today(), typical
    )
    meta = {
        "data_as_of": days,
        "counts": {
            "open_student_postings": len(postings),
            "duration_stated": sum(p["duration_status"] == "stated" for p in postings),
            "duration_from_dates": sum(p["duration_status"] == "inferred_from_dates" for p in postings),
            "employers_with_postings": len({p["employer_id"] for p in postings}),
            "employer_boards_tracked": sum(1 for c in rows if c["board_type"]),
            "programs_watched": len(programs["programs"]),
            "companies": len(companies),
            "new_today": sum(p["first_seen"] == days["postings"] for p in postings),
            "pay_stated": sum(p["pay_min"] is not None for p in postings),
        },
    }
    if data_root is not None and (data_root / "raw").is_dir():  # no checkout means no text: keep what we have
        meta["counts"]["descriptions"] = write_descriptions(
            [r for r in open_posting_hashes(con, processed) if r["id"] in {p["id"] for p in postings}],
            data_root,
            descriptions_dir,
        )
    out_dir.mkdir(parents=True, exist_ok=True)
    stats = build_stats(con, processed, {c["id"]: c["name"] for c in rows})
    for name, data in (
        ("postings", postings), ("programs", programs), ("meta", meta), ("companies", companies), ("stats", stats)
    ):  # fmt: skip
        text = json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True) + "\n"
        (out_dir / f"{name}.json").write_text(text, encoding="utf-8")
    calendar_dir = out_dir.parent / "calendar"
    calendar_dir.mkdir(parents=True, exist_ok=True)
    day = today or dt.date.today()
    stamp = dt.date.fromisoformat(days["postings"]) if days["postings"] else day
    for name, text in (
        ("programs", programs_ics(programs["programs"], SITE_URL, stamp)),
        ("hiring-windows", windows_ics(companies, SITE_URL, stamp, day)),
    ):
        (calendar_dir / f"{name}.ics").write_bytes(text.encode("utf-8"))
    return meta


if __name__ == "__main__":
    print(json.dumps(build(), indent=1))
