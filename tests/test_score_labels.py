"""Tests for scripts/score_labels.py: the seeded sample and the precision/recall arithmetic."""

from __future__ import annotations

import csv
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import score_labels as sl  # noqa: E402


def pred(pid: str, **changes: Any) -> dict[str, Any]:
    base = {"id": pid, "employer_id": "acme", "title": "Data Co-op", "status": "open", "url": f"https://x/{pid}",
            "description_hash": "h", "track": "data_science", "terms": ["Summer 2027"], "term_status": "stated",
            "duration_options_months": [4.0], "pay_min": 30.0, "pay_max": 35.0}  # fmt: skip
    return base | changes


def label(pid: str, **values: str) -> dict[str, str]:
    row = dict.fromkeys(sl.LABEL_COLUMNS, "") | {"id": pid, "done": "y"}
    return row | {"track": "data_science", "term": "Summer 2027", "duration_months": "4", "pay_min": "30",
                  "pay_max": "35"} | values  # fmt: skip


def test_sample_is_seeded_sorted_and_capped() -> None:
    ids = [f"p{i:03d}" for i in range(200)]
    first = sl.draw_sample(ids)
    assert first == sl.draw_sample(list(reversed(ids)))  # same draw whatever the input order
    assert len(first) == 50 and first == sorted(first) and len(set(first)) == 50
    assert sl.draw_sample(ids[:10]) == ids[:10]


def test_export_has_blank_labels_and_no_extractor_answers(tmp_path: Path) -> None:
    postings = {f"p{i}": pred(f"p{i}", status="closed" if i % 2 else "open") for i in range(60)}
    out = tmp_path / "sample.csv"
    ids = sl.export(postings, out, data_root=None)
    with out.open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert [r["id"] for r in rows] == ids and len(rows) == 50
    assert list(rows[0]) == sl.EXPORT_COLUMNS + sl.LABEL_COLUMNS
    assert all(r[c] == "" for r in rows for c in sl.LABEL_COLUMNS)
    assert all((r["site_url"] != "") == (r["status"] == "open") for r in rows)


def test_score_precision_and_recall() -> None:
    postings = {
        "a": pred("a"),  # all correct
        "b": pred("b", track="software", terms=[], pay_min=None, pay_max=None),  # wrong track; misses term and pay
        "c": pred("c", terms=["Fall 2027"], duration_options_months=[4.0, 8.0]),  # wrong term and length
        "d": pred("d", terms=[], duration_options_months=[], pay_min=None, pay_max=None),  # rightly finds nothing
    }
    labels = [
        label("a"),
        label("b"),
        label("c", term="summer 2027"),  # the label says 4 months
        label("d", term="", duration_months="", pay_min="", pay_max=""),
        label("gone"),  # no longer in the processed data: skipped
    ]
    scores = {name: (str(p), str(r)) for name, p, r in sl.score(labels, postings)}
    assert scores["track"][0].startswith("3/4 ") and scores["track"][1].startswith("3/4 ")
    assert scores["term"][0].startswith("1/2 ") and scores["term"][1].startswith("1/3 ")
    assert scores["duration_months"][0].startswith("2/3 ") and scores["duration_months"][1].startswith("2/3 ")
    assert scores["pay_min"][0].startswith("2/2 ") and scores["pay_min"][1].startswith("2/3 ")


def test_track_breakdown_and_inferred_terms() -> None:
    postings = {"a": pred("a", track="design", term_status="inferred"), "b": pred("b", track="design")}
    labels = [label("a", track="design"), label("b", track="data_analytics")]
    rows = {t: (str(p), str(r)) for t, p, r in sl.score_by_track(labels, postings)}
    assert rows["design"][0].startswith("1/2 ") and rows["design"][1].startswith("1/1 ")
    assert rows["data_analytics"][1].startswith("0/1 ")
    assert str(sl.score_inferred_terms(labels, postings)).startswith("1/1 ")


def test_only_rows_marked_done_are_scored(tmp_path: Path) -> None:
    path = tmp_path / "sample.csv"
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=sl.EXPORT_COLUMNS + sl.LABEL_COLUMNS, restval="")
        writer.writeheader()
        writer.writerow({"id": "a", "track": "software", "done": "Y"})
        writer.writerow({"id": "b", "track": "software"})
    assert [r["id"] for r in sl.read_done(path)] == ["a"]
