"""Load the processed data into the Azure SQL warehouse (ADR 0011).

The warehouse is an add-on: the site never reads it. Each daily run replaces every table
in one transaction, so a failed load leaves yesterday's data in place and a rerun is safe.

    python -m pipeline.cli load-warehouse

Connection settings come from the environment (repository variables in Actions, not secrets):
AZURE_SQL_SERVER (e.g. "cooprad-sql.database.windows.net") and AZURE_SQL_DATABASE. The login
is a Microsoft Entra token for whoever `az login` / azure/login signed in as, so there is no
password anywhere.
"""

from __future__ import annotations

import datetime as dt
import math
import os
import re
import struct
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any, Protocol

import duckdb

from pipeline.companies import load_companies

ROOT = Path(__file__).resolve().parent.parent
SCHEMA_SQL = ROOT / "cloud" / "sql" / "schema.sql"

# Column order of each table; the loader writes rows in this order.
TABLE_COLUMNS: dict[str, list[str]] = {
    "companies": [
        "id", "name", "sector", "show_on_site", "board_type", "board_token", "hq_province",
        "hiring_months", "website", "careers_url",
    ],
    "postings": [
        "id", "source", "employer_id", "title", "url", "location_raw", "in_canada", "province", "provinces",
        "remote", "term", "terms", "term_status", "term_start", "term_end", "duration_months",
        "duration_min_months", "duration_max_months", "duration_is_range", "duration_status", "track",
        "is_student_role", "role_type", "status", "first_seen", "last_seen", "posted_on", "deadline",
        "pay_min", "pay_max", "pay_period", "pay_currency", "work_auth", "existing_vacancy", "ai_screening",
    ],
    "program_pages": [
        "program_id", "employer_id", "name", "url", "last_checked", "last_fetch_ok", "last_changed", "expected_open",
    ],
    "program_changes": ["program_id", "changed_on", "kind", "change_excerpt"],
}  # fmt: skip

Row = tuple[Any, ...]

PAUSED_MARKERS = ("40613", "not currently available")  # serverless database waking from auto-pause


def connect_with_retry[T](
    open_connection: Callable[[], T], attempts: int = 6, sleep: Callable[[float], None] = time.sleep
) -> T:
    """Open a connection, waiting while a paused serverless database resumes (it refuses the first
    logins with error 40613 for up to a minute). Any other error fails at once."""
    for attempt in range(1, attempts + 1):
        try:
            return open_connection()
        except Exception as err:
            if attempt == attempts or not any(m in str(err) for m in PAUSED_MARKERS):
                raise
            sleep(min(5 * 2 ** (attempt - 1), 30))
    raise AssertionError("unreachable")


class Cursor(Protocol):
    def execute(self, sql: str, *params: Any) -> Any: ...
    def executemany(self, sql: str, rows: Sequence[Row]) -> Any: ...


class Connection(Protocol):
    def cursor(self) -> Any: ...
    def commit(self) -> None: ...
    def rollback(self) -> None: ...


def _clean(value: Any) -> Any:
    """Parquet values to what a SQL driver takes: NaN to None, lists to ";"-joined text."""
    if value is None:
        return None
    if isinstance(value, float) and math.isnan(value):
        return None
    if isinstance(value, list):
        return ";".join(_number(v) if isinstance(v, float) else str(v) for v in value) or None
    return value


def _number(v: float) -> str:
    return str(int(v)) if v.is_integer() else str(v)


def _parquet_rows(path: Path, sql: str) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    con = duckdb.connect()
    try:
        cur = con.execute(sql.format(path=path.as_posix()))
        names = [c[0] for c in cur.description or []]
        return [dict(zip(names, row, strict=True)) for row in cur.fetchall()]
    finally:
        con.close()


def warehouse_tables(processed: Path, companies_csv: Path) -> dict[str, list[Row]]:
    """Every warehouse table as rows in TABLE_COLUMNS order. Pure: reads files, writes nothing."""
    companies = [
        (
            c["id"], c["name"], c["sector"] or None, c["show"] == "yes", c["board_type"] or None,
            c["board_token"] or None, c["hq_province"] or None, c["hiring_months"] or None,
            c["website"] or None, c["careers_url"] or None,
        )
        for c in load_companies(companies_csv)
    ]  # fmt: skip

    if not (processed / "postings.parquet").exists():  # never replace the table with nothing
        raise FileNotFoundError(processed / "postings.parquet")
    postings: list[Row] = []
    for p in _parquet_rows(processed / "postings.parquet", "SELECT * FROM read_parquet('{path}') ORDER BY id"):
        months = [float(m) for m in (p.get("duration_options_months") or [])]
        record = p | {
            "duration_months": months,
            "duration_min_months": min(months) if months else None,
            "duration_max_months": max(months) if months else None,
            "duration_is_range": bool(p.get("duration_is_range")),
        }
        postings.append(tuple(_clean(record.get(col)) for col in TABLE_COLUMNS["postings"]))

    pages = [
        tuple(_clean(r.get(col)) for col in TABLE_COLUMNS["program_pages"])
        for r in _parquet_rows(processed / "program_watch.parquet", "SELECT * FROM read_parquet('{path}') ORDER BY 1")
    ]
    changes = [
        tuple(_clean(r.get(col)) for col in TABLE_COLUMNS["program_changes"])
        for r in _parquet_rows(
            processed / "program_changes.parquet", "SELECT * FROM read_parquet('{path}') ORDER BY 1, 2"
        )
    ]
    return {"companies": companies, "postings": postings, "program_pages": pages, "program_changes": changes}


def schema_batches(sql: str) -> list[str]:
    """Split a T-SQL script on lines that hold only GO, dropping empty batches."""
    return [b.strip() for b in re.split(r"^\s*GO\s*$", sql, flags=re.MULTILINE | re.IGNORECASE) if b.strip()]


def load(tables: dict[str, list[Row]], conn: Connection, git_sha: str | None = None) -> dict[str, int]:
    """Create missing tables, then replace every table's rows in one transaction."""
    cur = conn.cursor()
    try:
        for batch in schema_batches(SCHEMA_SQL.read_text(encoding="utf-8")):
            cur.execute(batch)
        if hasattr(cur, "fast_executemany"):
            cur.fast_executemany = True
        for table, columns in TABLE_COLUMNS.items():
            cur.execute(f"DELETE FROM radar.{table}")
            rows = tables.get(table, [])
            if rows:
                marks = ", ".join("?" for _ in columns)
                cur.executemany(f"INSERT INTO radar.{table} ({', '.join(columns)}) VALUES ({marks})", rows)
        cur.execute(
            "INSERT INTO radar.load_runs (git_sha, postings, companies) VALUES (?, ?, ?)",
            git_sha,
            len(tables.get("postings", [])),
            len(tables.get("companies", [])),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return {table: len(rows) for table, rows in tables.items()}


def connect() -> Any:  # pragma: no cover - needs Azure
    """A pyodbc connection to the warehouse, signed in with a Microsoft Entra access token."""
    import pyodbc
    from azure.identity import DefaultAzureCredential

    server, database = os.environ["AZURE_SQL_SERVER"], os.environ["AZURE_SQL_DATABASE"]
    token = DefaultAzureCredential().get_token("https://database.windows.net/.default").token.encode("utf-16-le")
    sql_copt_ss_access_token = 1256  # the driver's attribute for an Entra token
    return connect_with_retry(
        lambda: pyodbc.connect(
            f"Driver={{ODBC Driver 18 for SQL Server}};Server=tcp:{server},1433;Database={database};"
            "Encrypt=yes;TrustServerCertificate=no;Connection Timeout=60",
            attrs_before={sql_copt_ss_access_token: struct.pack(f"<I{len(token)}s", len(token), token)},
        )
    )


def today_utc() -> dt.date:
    return dt.datetime.now(dt.UTC).date()
