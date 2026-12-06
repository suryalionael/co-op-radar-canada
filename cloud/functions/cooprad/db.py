"""Reading the warehouse from the Function App, signed in with its managed identity."""

from __future__ import annotations

import datetime as dt
import decimal
import os
import struct
import time
from collections.abc import Callable
from contextlib import closing
from typing import Any


def json_safe(value: Any) -> Any:
    if isinstance(value, dt.datetime | dt.date):
        return value.isoformat()
    if isinstance(value, decimal.Decimal):
        return float(value)
    return value


def rows(cursor: Any) -> list[dict[str, Any]]:
    names = [c[0] for c in cursor.description]
    return [{n: json_safe(v) for n, v in zip(names, r, strict=True)} for r in cursor.fetchall()]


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


def connect() -> Any:  # pragma: no cover - needs Azure
    import pyodbc
    from azure.identity import DefaultAzureCredential

    driver = next(
        (d for d in ("ODBC Driver 18 for SQL Server", "ODBC Driver 17 for SQL Server") if d in pyodbc.drivers()),
        "ODBC Driver 18 for SQL Server",
    )
    token = DefaultAzureCredential().get_token("https://database.windows.net/.default").token.encode("utf-16-le")
    return connect_with_retry(
        lambda: pyodbc.connect(
            f"Driver={{{driver}}};Server=tcp:{os.environ['SQL_SERVER']},1433;Database={os.environ['SQL_DATABASE']};"
            "Encrypt=yes;TrustServerCertificate=no;Connection Timeout=30",
            attrs_before={1256: struct.pack(f"<I{len(token)}s", len(token), token)},
        )
    )


def query(sql: str, params: list[Any] | None = None) -> list[dict[str, Any]]:  # pragma: no cover - needs Azure
    with closing(connect()) as conn:  # pyodbc's own `with` commits but doesn't close
        cur = conn.cursor()
        cur.execute(sql, *(params or []))
        return rows(cur)
