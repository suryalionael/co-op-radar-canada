"""The warehouse load replaces every table in one transaction and never leaves half a load behind."""

from __future__ import annotations

import csv
import datetime as dt
import re
from pathlib import Path
from typing import Any

import pytest
from test_build_site_data import posting

from pipeline.companies import COLUMNS
from pipeline.models import DurationStatus, Province, Status
from pipeline.postings import write_postings
from pipeline.warehouse import SCHEMA_SQL, TABLE_COLUMNS, load, schema_batches, warehouse_tables


class FakeCursor:
    def __init__(self, fail_on: str | None = None) -> None:
        self.statements: list[str] = []
        self.inserted: dict[str, list[tuple[Any, ...]]] = {}
        self.fail_on = fail_on
        self.fast_executemany = False

    def execute(self, sql: str, *params: Any) -> None:
        self.statements.append(sql)

    def executemany(self, sql: str, rows: list[tuple[Any, ...]]) -> None:
        table = sql.split()[2].removeprefix("radar.")
        if self.fail_on == table:
            raise RuntimeError("insert failed")
        self.statements.append(sql)
        self.inserted[table] = list(rows)


class FakeConnection:
    def __init__(self, cursor: FakeCursor) -> None:
        self._cursor, self.commits, self.rollbacks = cursor, 0, 0

    def cursor(self) -> FakeCursor:
        return self._cursor

    def commit(self) -> None:
        self.commits += 1

    def rollback(self) -> None:
        self.rollbacks += 1


def write_companies_csv(path: Path) -> Path:
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS, lineterminator="\n", restval="")
        w.writeheader()
        w.writerow({"id": "acme", "name": "Acme", "show": "yes", "board_type": "lever", "board_token": "acme",
                    "notes": "PRIVATE", "hiring_months": "Sep-Oct"})  # fmt: skip
        w.writerow({"id": "hidden", "name": "Hidden", "show": "no"})
    return path


def test_tables_have_every_posting_with_flattened_fields(tmp_path: Path) -> None:
    processed = tmp_path / "processed"
    write_postings(
        [
            posting("a", duration_options_months=[4.0, 8.0], provinces=[Province.ON, Province.BC]),
            posting(
                "b", status=Status.closed, duration_options_months=[], duration_status=DurationStatus.not_stated,
                first_seen=dt.date(2026, 10, 1),
            ),
        ],
        processed / "postings.parquet",
    )  # fmt: skip
    tables = warehouse_tables(processed, write_companies_csv(tmp_path / "companies.csv"))
    rows = {r[0]: dict(zip(TABLE_COLUMNS["postings"], r, strict=True)) for r in tables["postings"]}
    assert set(rows) == {"a", "b"}  # open and closed, for history
    a = rows["a"]
    assert (a["duration_months"], a["duration_min_months"], a["duration_max_months"]) == ("4;8", 4.0, 8.0)
    assert a["provinces"] == "ON;BC" and a["terms"] == "Summer 2027"
    assert a["first_seen"] == dt.date(2026, 11, 2) and a["in_canada"] is True
    b = rows["b"]
    assert (b["duration_months"], b["duration_min_months"], b["status"]) == (None, None, "closed")
    companies = {r[0]: dict(zip(TABLE_COLUMNS["companies"], r, strict=True)) for r in tables["companies"]}
    assert companies["acme"]["show_on_site"] is True and companies["hidden"]["show_on_site"] is False
    assert "PRIVATE" not in repr(tables)  # the notes column never leaves the repo
    assert tables["program_pages"] == [] and tables["program_changes"] == []  # no files, no rows


def test_every_row_matches_its_column_count(tmp_path: Path) -> None:
    processed = tmp_path / "processed"
    write_postings([posting("a")], processed / "postings.parquet")
    tables = warehouse_tables(processed, write_companies_csv(tmp_path / "companies.csv"))
    for table, rows in tables.items():
        assert all(len(r) == len(TABLE_COLUMNS[table]) for r in rows), table


def test_load_replaces_each_table_in_one_transaction() -> None:
    cur = FakeCursor()
    conn = FakeConnection(cur)
    tables: dict[str, list[tuple[Any, ...]]] = {
        "companies": [("acme",) * len(TABLE_COLUMNS["companies"])],
        "postings": [],
        "program_pages": [],
        "program_changes": [],
    }
    counts = load(tables, conn, git_sha="abc123")
    assert counts == {"companies": 1, "postings": 0, "program_pages": 0, "program_changes": 0}
    assert conn.commits == 1 and conn.rollbacks == 0
    deletes = [s for s in cur.statements if s.startswith("DELETE")]
    assert deletes == [f"DELETE FROM radar.{t}" for t in TABLE_COLUMNS]  # every table emptied, even with no rows
    assert cur.fast_executemany is True
    assert cur.statements[-1].startswith("INSERT INTO radar.load_runs")
    first_delete = cur.statements.index("DELETE FROM radar.companies")
    assert all("CREATE" in s or "IF " in s for s in cur.statements[:first_delete])  # schema first


def test_a_failed_insert_rolls_everything_back() -> None:
    cur = FakeCursor(fail_on="postings")
    conn = FakeConnection(cur)
    tables = {t: [("x",) * len(c)] for t, c in TABLE_COLUMNS.items()}
    with pytest.raises(RuntimeError):
        load(tables, conn)
    assert (conn.commits, conn.rollbacks) == (0, 1)


def test_schema_splits_into_batches_on_go() -> None:
    batches = schema_batches(SCHEMA_SQL.read_text(encoding="utf-8"))
    assert len(batches) >= 7 and not any(b.upper() == "GO" for b in batches)
    assert all("CREATE OR ALTER VIEW" not in b or b.lstrip("- \n").count("CREATE") == 1 for b in batches)
    assert schema_batches("SELECT 1\nGO\n\ngo  \nSELECT 2") == ["SELECT 1", "SELECT 2"]


def test_a_very_long_location_fits_new_and_existing_tables(tmp_path: Path) -> None:
    location = " / ".join(f"Office {n}, Toronto, Ontario, Canada" for n in range(100))  # some employers list every site
    processed = tmp_path / "processed"
    write_postings([posting("a", location_raw=location)], processed / "postings.parquet")
    tables = warehouse_tables(processed, write_companies_csv(tmp_path / "companies.csv"))
    assert tables["postings"][0][TABLE_COLUMNS["postings"].index("location_raw")] == location  # nothing is cut off

    cur = FakeCursor()
    load(tables, FakeConnection(cur))
    create = next(i for i, s in enumerate(cur.statements) if "CREATE TABLE radar.postings" in s)
    assert re.search(r"location_raw\s+NVARCHAR\(MAX\)\s+NULL", cur.statements[create])
    # Tables made before December 2026 have NVARCHAR(1000): widened in place, before any row is touched.
    widen = next((i for i, s in enumerate(cur.statements) if "ALTER COLUMN location_raw NVARCHAR(MAX) NULL" in s), None)
    assert widen is not None and create < widen < cur.statements.index("DELETE FROM radar.companies")


def test_a_missing_postings_file_refuses_to_load(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):  # never replace the table with nothing
        warehouse_tables(tmp_path / "processed", write_companies_csv(tmp_path / "companies.csv"))


def test_warehouse_connect_retries_a_paused_database() -> None:
    from pipeline.warehouse import connect_with_retry

    calls = {"n": 0}

    def flaky() -> str:
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("Database is not currently available (40613)")
        return "conn"

    assert connect_with_retry(flaky, sleep=lambda s: None) == "conn"
