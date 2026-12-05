"""Reading the warehouse from the Function App, signed in with its managed identity."""

from __future__ import annotations

import datetime as dt
import decimal
import os
import struct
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


def connect() -> Any:  # pragma: no cover - needs Azure
    import pyodbc
    from azure.identity import DefaultAzureCredential

    driver = next(
        (d for d in ("ODBC Driver 18 for SQL Server", "ODBC Driver 17 for SQL Server") if d in pyodbc.drivers()),
        "ODBC Driver 18 for SQL Server",
    )
    token = DefaultAzureCredential().get_token("https://database.windows.net/.default").token.encode("utf-16-le")
    return pyodbc.connect(
        f"Driver={{{driver}}};Server=tcp:{os.environ['SQL_SERVER']},1433;Database={os.environ['SQL_DATABASE']};"
        "Encrypt=yes;TrustServerCertificate=no;Connection Timeout=30",
        attrs_before={1256: struct.pack(f"<I{len(token)}s", len(token), token)},
    )


def query(sql: str, params: list[Any] | None = None) -> list[dict[str, Any]]:  # pragma: no cover - needs Azure
    with connect() as conn:
        cur = conn.cursor()
        cur.execute(sql, *(params or []))
        return rows(cur)
