"""The company list: a spreadsheet the team edits, kept in the repo as config/companies.csv.

The Google Sheet is the source of truth. A daily step downloads it as CSV, checks it,
and writes the committed copy (see `sync_sheet`); everything else reads that copy.
Because the sheet is edited by hand, every cell is validated and a bad sheet is
rejected whole, with a message that names each problem and its sheet row.

Columns (extra columns are ignored):

    id              stable key, lowercase letters, digits, "-" and "_"; never changed once used
    name, sector    shown on the site
    show            "yes" or "no" (blank means yes); "no" hides the company and its postings
    website, careers_url
                    optional https links
    board_type, board_token
                    greenhouse, lever, ashby, workday or deloitte, and the board's token; blank means no feed.
                    A workday token is tenant.wdN.site[+site], for ADR 0012's approved tenants only;
                    the deloitte token is careers.deloitte.ca (ADR 0013). Workday boards are linked
                    to but not fetched (STOPPED_SOURCES in pipeline/models.py)
    hq_province     optional
    hiring_months   researched months, e.g. "Sep-Oct", "9,10", "Nov-Jan" (wraps the year)
    hiring_note, hiring_source
                    where the hiring months came from, shown with them
    notes           internal; never published
"""

from __future__ import annotations

import csv
import io
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pipeline.models import STOPPED_SOURCES
from pipeline.sources import deloitte, workday

COLUMNS = [
    "id",
    "name",
    "sector",
    "show",
    "website",
    "careers_url",
    "board_type",
    "board_token",
    "hq_province",
    "hiring_months",
    "hiring_note",
    "hiring_source",
    "notes",
]
BOARD_TYPES = {"greenhouse", "lever", "ashby", "workday", "deloitte"}
TOKEN_CHECKS = {"workday": workday.parse_token, "deloitte": deloitte.check_token}  # sources with a fixed token shape
ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]*$")
TOKEN_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")  # goes into board URLs, so no "/", "?" or ".."
MONTH_NAMES = {
    name: i + 1
    for i, name in enumerate(
        [
            "january",
            "february",
            "march",
            "april",
            "may",
            "june",
            "july",
            "august",
            "september",
            "october",
            "november",
            "december",
        ]
    )
}
MONTH_ALIASES = {name[:3]: n for name, n in MONTH_NAMES.items()} | {"sept": 9}


class SheetError(ValueError):
    """The sheet is not usable. `problems` lists every reason, each naming its row."""

    def __init__(self, problems: list[str]):
        self.problems = problems
        super().__init__("; ".join(problems))


def _month(token: str) -> int:
    t = token.strip().lower().rstrip(".")
    if t.isdigit() and 1 <= int(t) <= 12:
        return int(t)
    if t in MONTH_NAMES:
        return MONTH_NAMES[t]
    if t in MONTH_ALIASES:
        return MONTH_ALIASES[t]
    raise ValueError(f"not a month: {token.strip()!r}")


def parse_hiring_months(text: str) -> list[int]:
    """Month numbers in order, e.g. "Sep-Oct" -> [9, 10]; "Nov-Jan" -> [11, 12, 1]; "" -> []."""
    text = text.strip()
    if not text:
        return []
    months: list[int] = []
    for part in text.split(","):
        ends = re.split(r"\s*(?:-|–|—|\bto\b)\s*", part.strip(), maxsplit=1, flags=re.IGNORECASE)
        if len(ends) == 2:
            start, end = _month(ends[0]), _month(ends[1])
            run = [(start - 1 + i) % 12 + 1 for i in range(((end - start) % 12) + 1)]
        else:
            run = [_month(ends[0])]
        months += [m for m in run if m not in months]
    return months


def parse_companies(csv_text: str) -> list[dict[str, str]]:
    """Validate a sheet exported as CSV and return its rows. Raises SheetError listing every problem."""
    if not csv_text.strip():
        raise SheetError(["the sheet is empty"])
    reader = csv.DictReader(io.StringIO(csv_text.lstrip("﻿")))
    missing = [c for c in COLUMNS if c not in (reader.fieldnames or [])]
    if missing:
        raise SheetError([f"missing columns: {', '.join(missing)}"])

    rows: list[dict[str, str]] = []
    problems: list[str] = []
    seen: dict[str, int] = {}
    for number, raw in enumerate(reader, start=2):  # the header is sheet row 1
        row = {c: (raw.get(c) or "").strip() for c in COLUMNS}
        if not any(row.values()):
            continue
        row["show"] = (row["show"] or "yes").lower()
        row["board_type"] = row["board_type"].lower()

        def bad(column: str, why: str, number: int = number) -> None:
            problems.append(f"row {number}: {column} {why}")

        if not ID_PATTERN.match(row["id"]):
            bad("id", f"must be lowercase letters, digits, - or _ (got {row['id']!r})")
        elif row["id"] in seen:
            problems.append(f"row {number}: duplicate id {row['id']!r} (also row {seen[row['id']]})")
        else:
            seen[row["id"]] = number
        if not row["name"]:
            bad("name", "is empty")
        if row["show"] not in {"yes", "no"}:
            bad("show", f"must be yes or no (got {row['show']!r})")
        if row["board_type"] and row["board_type"] not in BOARD_TYPES:
            bad("board_type", f"must be one of {', '.join(sorted(BOARD_TYPES))} (got {row['board_type']!r})")
        if row["board_type"] and not row["board_token"]:
            bad("board_token", "is required when board_type is set")
        elif row["board_type"] in TOKEN_CHECKS:
            try:
                TOKEN_CHECKS[row["board_type"]](row["board_token"])
            except ValueError as err:
                bad("board_token", str(err))
        elif row["board_token"] and not TOKEN_PATTERN.match(row["board_token"]):
            bad("board_token", f"may only use letters, digits, . _ - (got {row['board_token']!r})")
        for column in ("website", "careers_url"):
            if row[column] and not row[column].lower().startswith("https://"):
                bad(column, f"must start with https:// (got {row[column]!r})")
        try:
            parse_hiring_months(row["hiring_months"])
        except ValueError as err:
            bad("hiring_months", f"has a bad month ({err})")
        rows.append(row)

    if problems:
        raise SheetError(problems)
    if not rows:
        raise SheetError(["the sheet has no companies"])
    return rows


def load_companies(path: Path) -> list[dict[str, str]]:
    return parse_companies(path.read_text(encoding="utf-8"))


def load_employers(path: Path, include_hidden: bool = False) -> list[dict[str, Any]]:
    """Companies whose job board we read, shaped like the old employers.yaml entries."""
    return [
        {
            "id": r["id"],
            "name": r["name"],
            "sector": r["sector"] or None,
            "board_type": r["board_type"],
            "board_token": r["board_token"],
            "hq_province": r["hq_province"] or None,
        }
        for r in load_companies(path)
        if r["board_type"] and r["board_type"] not in STOPPED_SOURCES and (include_hidden or r["show"] == "yes")
    ]


MIN_KEPT_SHARE = 0.5  # a sheet with fewer than half the committed rows is treated as a mistake


@dataclass
class SyncResult:
    ok: bool
    rows: int = 0
    changed: bool = False
    reason: str | None = None


def _canonical(rows: list[dict[str, str]]) -> str:
    """The committed form: our columns, in order, LF line endings, so Google's formatting never causes a diff."""
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=COLUMNS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue()


def sync_sheet(fetch: Callable[[], str], committed: Path) -> SyncResult:
    """Replace the committed CSV with the sheet's current content, or keep the last good copy.

    Nothing is written unless the download worked, the sheet validates, and it still has at least
    half the committed rows (a cleared or sorted-over sheet must not wipe the site).
    """
    try:
        rows = parse_companies(fetch())
    except SheetError as err:
        return SyncResult(False, reason=f"invalid sheet: {'; '.join(err.problems)}")
    except Exception as err:  # the download itself: network, HTTP status, a sign-in page
        return SyncResult(False, reason=f"could not read the sheet: {err}")

    previous = previous_boards = 0
    if committed.exists():
        try:
            old = load_companies(committed)
            previous, previous_boards = len(old), sum(1 for r in old if r["board_type"])
        except SheetError:
            pass  # a broken committed copy must not block a good sheet
    boards = sum(1 for r in rows if r["board_type"])
    if previous_boards and boards < previous_boards * MIN_KEPT_SHARE:
        return SyncResult(
            False,
            rows=len(rows),
            reason=f"refused: the sheet has {boards} companies with a job board and the committed list has "
            f"{previous_boards} (under {MIN_KEPT_SHARE:.0%}); were the board_type or board_token columns overwritten?",
        )
    if previous and len(rows) < previous * MIN_KEPT_SHARE:
        return SyncResult(
            False,
            rows=len(rows),
            reason=f"refused: the sheet has {len(rows)} companies and the committed list has {previous} "
            f"(under {MIN_KEPT_SHARE:.0%}); fix the sheet (a hand edit to {committed.name} "
            "is overwritten by the next good sync)",
        )

    text = _canonical(rows)
    changed = not committed.exists() or committed.read_text(encoding="utf-8") != text
    if changed:
        committed.parent.mkdir(parents=True, exist_ok=True)
        tmp = committed.with_suffix(".csv.tmp")
        tmp.write_text(text, encoding="utf-8")
        tmp.replace(committed)
    return SyncResult(True, rows=len(rows), changed=changed)
