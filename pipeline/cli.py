"""Command line entry points used by the daily Action.

    python -m pipeline.cli fetch-postings   --data-root data-branch
    python -m pipeline.cli process-postings --data-root data-branch
    python -m pipeline.cli fetch-programs   --data-root data-branch
    python -m pipeline.cli fetch-adzuna     --data-root data-branch   # ADR 0015; needs ADZUNA_APP_ID/KEY
    python -m pipeline.cli process-programs --data-root data-branch
    python -m pipeline.cli sync-companies   --url <sheet csv link>   # Google Sheet -> config/companies.csv
    python -m pipeline.cli build-site-data  # data/processed -> site/public/data
    python -m pipeline.cli load-warehouse   # data/processed -> Azure SQL (ADR 0011)
    python -m pipeline.cli label-sheet      --data-root data-branch
    python -m pipeline.cli evaluate         --data-root data-branch
    python -m pipeline.cli agreement        # postings.csv vs postings_second.csv
    python -m pipeline.cli reference-recall --data-root data-branch   # recall vs the curated list (ADR 0007)

Fetch commands write raw snapshots to the data root (a checkout of the `data`
branch). Process commands rebuild data/processed/ from every snapshot. Each
command appends one line to data/run_log.jsonl. A source that fails is logged
and skipped; it never stops the other sources.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
from pathlib import Path
from typing import Any

import httpx

from pipeline import build_site_data, program_watch, reference_recall
from pipeline.companies import load_companies, load_employers, sync_sheet
from pipeline.evaluate import (
    agreement,
    agreement_table,
    baseline_table,
    compare_with_baseline,
    markdown_table,
    read_labels,
    score,
    write_label_sheet,
)
from pipeline.postings import build_postings, write_postings
from pipeline.reference_list import fetch_raw, load_rows
from pipeline.sources import adzuna, fetch_board, keep_canadian, submissions
from pipeline.sources.http import FetchError, PoliteClient
from pipeline.storage import iter_programs_days, posting_days, read_postings_day, write_postings_day, write_programs_day

ROOT = Path(__file__).resolve().parent.parent
COMPANIES = ROOT / "config" / "companies.csv"
PROGRAMS = ROOT / "config" / "programs.yaml"
SUBMISSIONS = ROOT / "config" / "submissions.csv"
PROCESSED = ROOT / "data" / "processed"
RUN_LOG = ROOT / "data" / "run_log.jsonl"
LABELS = ROOT / "data" / "labels" / "postings.csv"
SECOND_LABELS = ROOT / "data" / "labels" / "postings_second.csv"  # second labeller, for agreement
REFERENCE_RAW = ROOT / "data" / "reference" / "raw"  # gitignored (ADR 0007)


def log_run(entry: dict[str, Any]) -> None:
    RUN_LOG.parent.mkdir(parents=True, exist_ok=True)
    with RUN_LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False, sort_keys=True, default=str) + "\n")
    print(json.dumps(entry, default=str))


def fetch_postings(data_root: Path, day: dt.date) -> int:
    employers = load_employers(COMPANIES)
    client = PoliteClient()
    boards, postings = [], []
    try:
        for employer in employers:
            status, kept = fetch_board(client, employer)
            boards.append(status)
            postings.extend(kept)
            if not status.ok:
                print(
                    f"board failed: {employer['board_type']}/{employer['board_token']}: {status.error}", file=sys.stderr
                )
    finally:
        client.close()
    try:
        sub_boards, sub_postings = submissions.load(SUBMISSIONS, day)
        boards.extend(sub_boards)
        postings.extend(keep_canadian(sub_postings))
        bad_submissions = []
    except ValueError as e:  # a bad row keeps every submission out today; the boards above still count
        bad_submissions = [f"submissions: {e}"]
        print(f"submissions not read: {e}", file=sys.stderr)
    sizes = write_postings_day(data_root, day, boards, postings)
    failed = [f"{b.source}/{b.board_token}: {b.error}" for b in boards if not b.ok] + bad_submissions
    log_run(
        {
            "command": "fetch-postings",
            "day": day,
            "boards": len(boards),
            "boards_failed": len(failed),
            "failed": failed,
            "postings_kept": len(postings),
            **sizes,
        }
    )
    # Exit non-zero only if every board failed: that points at the runner, not a source.
    return 1 if boards and len(failed) == len(boards) else 0


def tracked_company_keys() -> set[str]:
    """Companies whose postings we already read ourselves: from a board feed or reviewed submissions."""
    names = {e["name"] for e in load_employers(COMPANIES, include_hidden=True)}
    try:
        submitted = {r["employer_id"] for r in submissions.read_rows(SUBMISSIONS)}
    except (OSError, ValueError):
        submitted = set()
    names |= {c["name"] for c in load_companies(COMPANIES) if c["id"] in submitted}
    return {adzuna.company_key(n) for n in names}


def fetch_adzuna(data_root: Path, day: dt.date) -> int:
    """ADR 0015: today's Adzuna listings replace the last ones. No key, no fetch; a failure keeps the last list."""
    app_id, app_key = os.environ.get("ADZUNA_APP_ID", ""), os.environ.get("ADZUNA_APP_KEY", "")
    if not (app_id and app_key):
        log_run({"command": "fetch-adzuna", "ok": False, "reason": "no ADZUNA_APP_ID / ADZUNA_APP_KEY set"})
        return 0
    client = PoliteClient()
    try:
        listings = adzuna.fetch(client, app_id, app_key, tracked_company_keys())
    except FetchError as e:
        log_run({"command": "fetch-adzuna", "ok": False, "reason": str(e)})
        return 1
    finally:
        client.close()
    out = data_root / "adzuna" / "latest.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    snapshot = {"fetched_on": day.isoformat(), "listings": listings}
    out.write_text(json.dumps(snapshot, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    log_run({"command": "fetch-adzuna", "ok": True, "day": day})  # no count: ADR 0015
    return 0


def sync_companies(url: str) -> int:
    """Refresh config/companies.csv from the Google Sheet. A bad sheet keeps the last good copy and fails the step."""
    if not url:
        log_run({"command": "sync-companies", "ok": False, "reason": "no sheet url set (COMPANY_SHEET_CSV_URL)"})
        return 1

    def fetch() -> str:
        response = httpx.get(url, follow_redirects=True, timeout=30)
        response.raise_for_status()
        return response.text

    result = sync_sheet(fetch, COMPANIES)
    log_run(
        {
            "command": "sync-companies",
            "ok": result.ok,
            "rows": result.rows,
            "changed": result.changed,
            "reason": result.reason,
        }
    )
    return 0 if result.ok else 1


def load_warehouse() -> int:
    """Replace the Azure SQL warehouse tables with today's processed data. Needs the `azure` extras."""
    from pipeline import warehouse

    tables = warehouse.warehouse_tables(PROCESSED, COMPANIES)
    try:
        conn = warehouse.connect()
        counts = warehouse.load(tables, conn, git_sha=os.environ.get("GITHUB_SHA"))
    except Exception as err:
        log_run({"command": "load-warehouse", "ok": False, "reason": f"{type(err).__name__}: {err}"[:500]})
        return 1
    log_run({"command": "load-warehouse", "ok": True, **counts})
    return 0


def process_postings(data_root: Path) -> int:
    postings = build_postings(data_root)
    write_postings(postings, PROCESSED / "postings.parquet")
    student = [p for p in postings if p.is_student_role and p.in_canada and p.status == "open"]
    log_run(
        {
            "command": "process-postings",
            "postings": len(postings),
            "open_canadian_student": len(student),
            "with_stated_duration": sum(p.duration_status == "stated" for p in student),
        }
    )
    return 0


def fetch_programs(data_root: Path, day: dt.date) -> int:
    programs = program_watch.load_programs(PROGRAMS)
    client = PoliteClient(min_interval=2.0)
    now = dt.datetime.now(dt.UTC)
    try:
        records = [program_watch.fetch_program(client, p, now) for p in programs]
    finally:
        client.close()
    write_programs_day(data_root, day, records)
    failed = [f"{r['program_id']}: {r['error']}" for r in records if not r["ok"]]
    log_run({"command": "fetch-programs", "day": day, "pages": len(records), "failed": failed})
    return 1 if records and len(failed) == len(records) else 0


def process_programs(data_root: Path) -> int:
    programs = program_watch.load_programs(PROGRAMS)
    watch, changes = program_watch.build_program_watch(programs, list(iter_programs_days(data_root)))
    program_watch.write_program_watch(watch, changes, PROCESSED)
    log_run({"command": "process-programs", "pages": len(watch), "changes": len(changes)})
    return 0


def label_sheet(data_root: Path, limit: int = 200) -> int:
    """Add postings to data/labels/postings.csv for hand labelling (brief v1 item 4).

    Every open Canadian student posting first, up to `limit`. If there are fewer,
    the rest is filled with other Canadian postings, which still exercise the
    province and track extractors. Posting ids are hashes, so ordering by id is
    an unbiased shuffle that stays the same between runs. The chosen rows are
    written in that shuffled order too, so the sheet does not show the labeller
    which rows the pipeline counted as student roles.
    """
    postings = [p for p in build_postings(data_root) if p.in_canada and p.status == "open"]
    student = sorted((p for p in postings if p.is_student_role), key=lambda p: p.id)
    others = sorted((p for p in postings if not p.is_student_role), key=lambda p: p.id)
    chosen = sorted((student + others)[:limit], key=lambda p: p.id)
    already = {r["id"] for r in read_labels(LABELS)} if LABELS.exists() else set()
    added = write_label_sheet(chosen, LABELS, already)
    print(f"Added {added} rows to {LABELS.relative_to(ROOT)} ({len(student)} Canadian student postings open).")
    return 0


def evaluate(data_root: Path) -> int:
    postings = {p.id: p for p in build_postings(data_root)}
    labels = [r for r in read_labels(LABELS) if any((r.get(c) or "").strip() for c in ("track", "is_student_role"))]
    print(f"{len(labels)} labelled rows\n")
    print(markdown_table(score(labels, postings)))
    print("Our extractors vs a naive substring baseline, on the same rows:\n")
    print(baseline_table(compare_with_baseline(labels, postings)))
    return 0


def run_reference_recall(data_root: Path, offline: bool) -> int:
    """Recall of our open Canadian student postings against the curated list's open 2027 rows."""
    if not offline or not (REFERENCE_RAW / "README.md").exists():
        fetch_raw(REFERENCE_RAW)
    employers = load_employers(COMPANIES, include_hidden=True)
    candidates = reference_recall.reference_set(load_rows(REFERENCE_RAW), employers)
    outcomes = reference_recall.match(candidates, build_postings(data_root))
    days = posting_days(data_root)
    fetched = {(b.source, b.board_token) for b in (read_postings_day(data_root, days[-1])[0] if days else []) if b.ok}
    if not offline:
        client = PoliteClient()
        try:
            reference_recall.explain_misses(outcomes, client, fetched)
        finally:
            client.close()
    print(reference_recall.report(outcomes, reference_recall.term_cross_check(outcomes), fetched))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m pipeline.cli")
    parser.add_argument(
        "command",
        choices=[
            "fetch-postings",
            "process-postings",
            "fetch-programs",
            "fetch-adzuna",
            "process-programs",
            "build-site-data",
            "label-sheet",
            "evaluate",
            "agreement",
            "reference-recall",
            "sync-companies",
            "load-warehouse",
        ],
    )
    parser.add_argument("--data-root", type=Path, default=ROOT / "data-branch", help="checkout of the data branch")
    parser.add_argument("--date", type=dt.date.fromisoformat, default=None, help="snapshot date (default: today, UTC)")
    parser.add_argument(
        "--url", default="", help="sync-companies: the sheet's CSV export link (view-only, not a secret)"
    )
    parser.add_argument("--offline", action="store_true", help="reference-recall: no live board checks")
    args = parser.parse_args(argv)
    day = args.date or dt.datetime.now(dt.UTC).date()

    if args.command == "fetch-postings":
        return fetch_postings(args.data_root, day)
    if args.command == "process-postings":
        return process_postings(args.data_root)
    if args.command == "fetch-adzuna":
        return fetch_adzuna(args.data_root, day)
    if args.command == "fetch-programs":
        return fetch_programs(args.data_root, day)
    if args.command == "load-warehouse":
        return load_warehouse()
    if args.command == "sync-companies":
        return sync_companies(args.url)
    if args.command == "build-site-data":
        meta = build_site_data.build(data_root=args.data_root)
        log_run({"command": "build-site-data", **meta["counts"]})
        return 0
    if args.command == "label-sheet":
        return label_sheet(args.data_root)
    if args.command == "evaluate":
        return evaluate(args.data_root)
    if args.command == "reference-recall":
        return run_reference_recall(args.data_root, args.offline)
    if args.command == "agreement":
        first, second = read_labels(LABELS), read_labels(SECOND_LABELS)
        print(agreement_table(agreement(first, second)))
        return 0
    return process_programs(args.data_root)


if __name__ == "__main__":
    sys.exit(main())
