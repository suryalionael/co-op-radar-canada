"""Hand-label a random sample of postings and score the extractors against it.

    python scripts/score_labels.py export --data-root ../data-branch   # writes data/labels/sample.csv
    python scripts/score_labels.py                                      # scores the rows marked done

export draws a seeded random sample of SAMPLE_SIZE Canadian student postings (the
postings stats.json counts) and writes them with blank label columns. The extractor's
answers are not in the sheet, so labels are not anchored on them. With --data-root it
also writes data/labels/sample_text.md (not committed) with each posting's text, so
closed postings can be labelled too.

Fill in, from the posting itself, then put "y" in `done`:

- track: software | data_science | data_analytics | data_eng | ml_ai | business_ops |
  design | hardware | other
- term: e.g. "Summer 2027"; several separated by ";". If the posting names a season but
  no year, write the term it means (usually the next one). Blank if none.
- duration_months: options separated by ";" ("4;8"); a range by its two ends ("4;16").
  Blank if not stated.
- pay_min, pay_max: the numbers as the posting states them, in its own period (hourly,
  monthly...); both the same for a single figure. Blank if not stated.

A blank field in a row marked done means "the posting does not state it".

Scoring, per field, with 95% Wilson intervals:

- precision = correct / rows where the extractor gave a value
- recall    = correct / rows where the label has a value

Track always has a value, so its precision and recall are both accuracy; per-track
precision and recall are printed below it. Pay matches within PAY_TOLERANCE.
"""

from __future__ import annotations

import argparse
import csv
import random
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import duckdb

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from pipeline.evaluate import Ratio  # noqa: E402
from pipeline.storage import read_description  # noqa: E402
from pipeline.text import html_to_text  # noqa: E402

PROCESSED = ROOT / "data" / "processed" / "postings.parquet"
SAMPLE = ROOT / "data" / "labels" / "sample.csv"
SAMPLE_TEXT = SAMPLE.with_name("sample_text.md")
COMPANIES = ROOT / "config" / "companies.csv"
SITE = "https://co-op-radar-canada.vercel.app/jobs/"
SAMPLE_SIZE = 50
SEED = 20261212
PAY_TOLERANCE = 0.5
EXPORT_COLUMNS = ["id", "employer_id", "title", "status", "url", "site_url"]
LABEL_COLUMNS = ["track", "term", "duration_months", "pay_min", "pay_max", "done", "notes"]
DONE = {"y", "yes", "x", "1", "true"}


def load_postings(path: Path = PROCESSED, companies: Path = COMPANIES) -> dict[str, dict[str, Any]]:
    """Canadian student postings at companies shown on the site, by id: the stats.json population."""
    from pipeline.companies import load_companies

    shown = {c["id"] for c in load_companies(companies) if c["show"] == "yes"}
    result = duckdb.connect().execute(
        f"""SELECT id, employer_id, title, status, url, description_hash, track, terms, term_status,
                   duration_options_months, pay_min, pay_max
            FROM read_parquet('{path.as_posix()}') WHERE in_canada AND is_student_role ORDER BY id"""
    )
    columns = [d[0] for d in result.description]
    rows = [dict(zip(columns, r, strict=True)) for r in result.fetchall()]
    return {r["id"]: r for r in rows if r["employer_id"] in shown}


def draw_sample(ids: list[str], size: int = SAMPLE_SIZE, seed: int = SEED) -> list[str]:
    """A seeded random sample, sorted by id so the sheet's order says nothing about the draw."""
    return sorted(random.Random(seed).sample(sorted(ids), min(size, len(ids))))


def export(postings: dict[str, dict[str, Any]], out: Path, data_root: Path | None) -> list[str]:
    ids = draw_sample(list(postings))
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=EXPORT_COLUMNS + LABEL_COLUMNS, lineterminator="\n")
        writer.writeheader()
        for pid in ids:
            p = postings[pid]
            writer.writerow(
                {k: p[k] for k in ("id", "employer_id", "title", "status", "url")}
                | {"site_url": SITE + pid if p["status"] == "open" else ""}
            )
    if data_root is not None:
        parts = [f"# Label sample ({len(ids)} postings, seed {SEED})\n"]
        for pid in ids:
            p = postings[pid]
            text = html_to_text(read_description(data_root, p["description_hash"]))
            parts.append(f"\n---\n\n## {p['title']}\n\n`{pid}` · {p['employer_id']} · {p['url']}\n\n{text}\n")
        out.with_name("sample_text.md").write_text("".join(parts), encoding="utf-8")
    return ids


# --- Scoring -------------------------------------------------------------------


def _blank(value: str | None) -> bool:
    return not (value or "").strip()


def _terms(value: str) -> frozenset[str] | None:
    terms = frozenset(" ".join(t.split()).title() for t in value.split(";") if t.strip())
    return terms or None


def _months(value: str) -> frozenset[float] | None:
    months = frozenset(float(m) for m in value.replace(",", ";").split(";") if m.strip())
    return months or None


def _money(value: str) -> float | None:
    text = value.replace("$", "").replace(",", "").strip()
    return float(text) if text else None


def _same_money(a: object, b: object) -> bool:
    return isinstance(a, float) and isinstance(b, float) and abs(a - b) <= PAY_TOLERANCE


Field = tuple[
    str,
    Callable[[dict[str, str]], object | None],  # label value, None = not stated
    Callable[[dict[str, Any]], object | None],  # extractor value, None = no value
    Callable[[object, object], bool],
]
FIELDS: list[Field] = [
    ("track", lambda r: r["track"].strip() or None, lambda p: p["track"], lambda a, b: a == b),
    ("term", lambda r: _terms(r["term"]), lambda p: frozenset(p["terms"] or []) or None, lambda a, b: a == b),
    (
        "duration_months",
        lambda r: _months(r["duration_months"]),
        lambda p: frozenset(p["duration_options_months"] or []) or None,
        lambda a, b: a == b,
    ),
    ("pay_min", lambda r: _money(r["pay_min"]), lambda p: p["pay_min"], _same_money),
    ("pay_max", lambda r: _money(r["pay_max"]), lambda p: p["pay_max"], _same_money),
]


def score(labels: list[dict[str, str]], postings: dict[str, dict[str, Any]]) -> list[tuple[str, Ratio, Ratio]]:
    """(field, precision, recall) for every field, over the labelled rows whose posting still exists."""
    rows = [(r, postings[r["id"]]) for r in labels if r["id"] in postings]
    out = []
    for name, label_of, predict, same in FIELDS:
        given = correct_given = has_label = correct_labelled = 0
        for r, p in rows:
            label, pred = label_of(r), predict(p)
            correct = (label is None and pred is None) or (label is not None and pred is not None and same(label, pred))
            if pred is not None:
                given += 1
                correct_given += correct
            if label is not None:
                has_label += 1
                correct_labelled += correct
        out.append((name, Ratio(correct_given, given), Ratio(correct_labelled, has_label)))
    return out


def score_by_track(labels: list[dict[str, str]], postings: dict[str, dict[str, Any]]) -> list[tuple[str, Ratio, Ratio]]:
    """Per-track precision (of postings given that track) and recall (of postings labelled with it)."""
    pairs = [(r["track"].strip(), postings[r["id"]]["track"]) for r in labels if r["id"] in postings]
    tracks = sorted({t for pair in pairs for t in pair if t})
    return [
        (
            t,
            Ratio(sum(lab == pred == t for lab, pred in pairs), sum(pred == t for _, pred in pairs)),
            Ratio(sum(lab == pred == t for lab, pred in pairs), sum(lab == t for lab, _ in pairs)),
        )
        for t in tracks
    ]


def score_inferred_terms(labels: list[dict[str, str]], postings: dict[str, dict[str, Any]]) -> Ratio:
    """How often an inferred term (a season with no year) matches the label."""
    rows = [(r, postings[r["id"]]) for r in labels if r["id"] in postings]
    inferred = [(r, p) for r, p in rows if p["term_status"] == "inferred"]
    return Ratio(sum(_terms(r["term"]) == frozenset(p["terms"]) for r, p in inferred), len(inferred))


def read_done(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as f:
        return [r for r in csv.DictReader(f) if (r.get("done") or "").strip().lower() in DONE]


def table(title: str, rows: list[tuple[str, Ratio, Ratio]]) -> str:
    lines = [f"| {title} | Precision | Recall |", "|---|---|---|"]
    return "\n".join(lines + [f"| {name} | {p} | {r} |" for name, p, r in rows])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0] if __doc__ else None)
    parser.add_argument("command", nargs="?", default="score", choices=["score", "export"])
    parser.add_argument("--labels", type=Path, default=SAMPLE)
    parser.add_argument("--processed", type=Path, default=PROCESSED)
    parser.add_argument("--data-root", type=Path, help="raw data checkout, to write the posting texts on export")
    args = parser.parse_args(argv)
    postings = load_postings(args.processed)

    if args.command == "export":
        if args.labels.exists():
            print(f"{args.labels} exists; delete it first to draw a new sample.", file=sys.stderr)
            return 1
        ids = export(postings, args.labels, args.data_root)
        print(f"Wrote {len(ids)} of {len(postings)} postings to {args.labels} (seed {SEED})")
        return 0

    labels = read_done(args.labels)
    missing = [r["id"] for r in labels if r["id"] not in postings]
    print(f"{len(labels)} labelled rows ({len(missing)} no longer in the processed data)\n")
    if not labels:
        print('Fill in the label columns in the sheet and put "y" in `done`.')
        return 0
    print(table("Field", score(labels, postings)))
    print()
    print(table("Track", score_by_track(labels, postings)))
    print(f"\nInferred terms (season with no year) matching the label: {score_inferred_terms(labels, postings)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
