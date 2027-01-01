"""The site gets only open Canadian student postings, with employer names and evidence."""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import pyarrow.parquet as pq

from pipeline.build_site_data import build
from pipeline.models import (
    ChangeKind,
    DurationStatus,
    Posting,
    ProgramChange,
    ProgramWatch,
    Province,
    Remote,
    RoleType,
    Source,
    Status,
    TermStatus,
    Track,
)  # fmt: skip
from pipeline.postings import write_postings
from pipeline.program_watch import write_program_watch


def posting(pid: str, **changes: object) -> Posting:
    base = Posting(
        id=pid, source=Source.greenhouse, board_token="acme", employer_id="acme", title="Data Co-op",
        url=f"https://x/{pid}", location_raw="Toronto, ON", in_canada=True, province=Province.ON,
        provinces=[Province.ON], remote=Remote.hybrid, term="Summer 2027", terms=["Summer 2027"],
        term_status=TermStatus.stated, term_start=None, term_end=None, duration_options_months=[4.0],
        duration_is_range=False, duration_status=DurationStatus.stated,
        track=Track.data_science, is_student_role=True, role_type=RoleType.coop,
        evidence={"term": "Summer 2027", "duration": "4-month", "province": "Toronto"},
        description_hash="h", first_seen=dt.date(2026, 11, 2), last_seen=dt.date(2026, 11, 3),
        missed_fetches=0, status=Status.open,
    )  # fmt: skip
    return base.model_copy(update=changes)


def write_companies(path: Path, *rows: dict[str, str]) -> Path:
    """A companies.csv with the given rows; each needs id and name."""
    import csv

    from pipeline.companies import COLUMNS

    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS, lineterminator="\n", restval="")
        writer.writeheader()
        writer.writerows({"show": "yes", **r} for r in rows)
    return path


def setup(tmp_path: Path) -> tuple[Path, Path, Path]:
    processed, out = tmp_path / "processed", tmp_path / "out"
    employers = write_companies(tmp_path / "companies.csv", {"id": "acme", "name": "Acme Corp", "sector": "software"})
    return processed, out, employers


def test_empty_when_no_processed_data(tmp_path: Path) -> None:
    processed, out, employers = setup(tmp_path)
    meta = build(processed, out, employers, tmp_path / "none.jsonl")
    assert json.loads((out / "postings.json").read_text()) == []
    assert meta["counts"]["open_student_postings"] == 0
    assert meta["data_as_of"] == {"postings": None, "programs": None}


def test_only_open_canadian_student_postings(tmp_path: Path) -> None:
    processed, out, employers = setup(tmp_path)
    write_postings(
        [
            posting("a"),
            posting("b", first_seen=dt.date(2026, 11, 3)),
            posting("closed", status=Status.closed),
            posting("senior", is_student_role=False, title="Senior Engineer"),
            posting("usa", in_canada=False, provinces=[], province=Province.UNKNOWN),
        ],
        processed / "postings.parquet",
    )
    run_log = tmp_path / "run_log.jsonl"
    run_log.write_text(
        '{"command": "fetch-postings", "day": "2026-11-02"}\n{"command": "fetch-postings", "day": "2026-11-03"}\n'
    )
    meta = build(processed, out, employers, run_log)
    rows = json.loads((out / "postings.json").read_text())
    assert [r["id"] for r in rows] == ["b", "a"]  # newest first
    assert rows[0]["employer"] == "Acme Corp"
    assert rows[0]["evidence"] == {"term": "Summer 2027", "duration": "4-month"}
    assert rows[0]["first_seen"] == "2026-11-03"
    assert meta["data_as_of"]["postings"] == "2026-11-03"
    assert meta["counts"]["duration_stated"] == 2


def test_output_is_stable(tmp_path: Path) -> None:
    processed, out, employers = setup(tmp_path)
    write_postings([posting("a")], processed / "postings.parquet")
    build(processed, out, employers, tmp_path / "none.jsonl")
    first = (out / "postings.json").read_bytes()
    build(processed, out, employers, tmp_path / "none.jsonl")
    assert (out / "postings.json").read_bytes() == first


def test_programs(tmp_path: Path) -> None:
    processed, out, employers = setup(tmp_path)
    watch = [
        ProgramWatch(
            program_id="fswep", employer_id="goc", name="FSWEP", url="https://x", last_hash="h",
            last_checked=dt.date(2026, 11, 3), last_fetch_ok=True, last_changed=dt.date(2026, 11, 2),
            change_excerpt="Applications open", expected_open=None, expected_open_src=None,
        ),
        ProgramWatch(
            program_id="blocked", employer_id="prov", name="Blocked", url="https://y", last_hash=None,
            last_checked=dt.date(2026, 11, 3), last_fetch_ok=False, last_changed=None,
            change_excerpt=None, expected_open=None, expected_open_src=None,
        ),
    ]  # fmt: skip
    changes = [
        ProgramChange(
            program_id="fswep", changed_on=dt.date(2026, 11, 2), change_excerpt="Applications open",
            kind=ChangeKind.content_change,
        )
    ]  # fmt: skip
    write_program_watch(watch, changes, processed)
    build(processed, out, employers, tmp_path / "none.jsonl")
    data = json.loads((out / "programs.json").read_text())
    assert data["programs"][0]["last_changed"] == "2026-11-02"
    # a page that has never loaded is not "unchanged": the site needs to tell the two apart
    assert {p["program_id"]: p["ever_read"] for p in data["programs"]} == {"fswep": True, "blocked": False}
    assert data["changes"][0]["kind"] == "content_change"


def test_duration_range_reaches_the_site(tmp_path: Path) -> None:
    processed, out, employers = setup(tmp_path)
    write_postings(
        [posting("r", duration_options_months=[4.0, 16.0], duration_is_range=True), posting("o")],
        processed / "postings.parquet",
    )
    build(processed, out, employers, tmp_path / "none.jsonl")
    rows = {r["id"]: r for r in json.loads((out / "postings.json").read_text())}
    assert (rows["r"]["duration_options_months"], rows["r"]["duration_is_range"]) == ([4.0, 16.0], True)
    assert rows["o"]["duration_is_range"] is False


def test_older_parquet_without_the_range_column_still_builds(tmp_path: Path) -> None:
    processed, out, employers = setup(tmp_path)
    write_postings([posting("a")], processed / "postings.parquet")
    table = pq.read_table(processed / "postings.parquet")
    pq.write_table(
        table.drop_columns(["duration_is_range", "term_status", "flag_term_in_past"]), processed / "postings.parquet"
    )
    build(processed, out, employers, tmp_path / "none.jsonl")
    [row] = json.loads((out / "postings.json").read_text())
    assert row["duration_is_range"] is False
    assert row["term_status"] is None and row["flag_term_in_past"] is False


def test_unclear_and_past_terms_reach_the_site(tmp_path: Path) -> None:
    processed, out, employers = setup(tmp_path)
    write_postings(
        [
            posting(
                "spring", term=None, terms=[], term_status=TermStatus.ambiguous,
                evidence={"term_ambiguous": "Spring 2027", "province": "Toronto"},
            ),
            posting("past", term="Winter 2026", terms=["Winter 2026"], flag_term_in_past=True),
        ],
        processed / "postings.parquet",
    )  # fmt: skip
    build(processed, out, employers, tmp_path / "none.jsonl")
    rows = {r["id"]: r for r in json.loads((out / "postings.json").read_text())}
    assert rows["spring"]["term_status"] == "ambiguous"
    assert rows["spring"]["evidence"] == {"term_ambiguous": "Spring 2027"}  # province evidence stays out
    assert rows["past"]["flag_term_in_past"] is True


def test_companies(tmp_path: Path) -> None:
    processed, out, _ = setup(tmp_path)
    employers = write_companies(
        tmp_path / "companies.csv",
        {"id": "acme", "name": "Acme Corp", "sector": "software", "board_type": "lever", "board_token": "acme"},
        {"id": "zeta", "name": "Zeta", "sector": "fintech", "board_type": "ashby", "board_token": "zeta"},
        {"id": "government_of_canada", "name": "Government of Canada"},
    )
    write_postings(
        [
            posting("backlog", first_seen=dt.date(2026, 8, 1), status=Status.closed),
            posting("a", first_seen=dt.date(2026, 9, 2)),
            posting("b", first_seen=dt.date(2026, 9, 9), status=Status.closed),
            posting("c", first_seen=dt.date(2026, 10, 1), status=Status.closed),
            posting("senior", is_student_role=False, first_seen=dt.date(2026, 3, 1)),
        ],
        processed / "postings.parquet",
    )
    watch = [
        ProgramWatch(
            program_id="fswep", employer_id="goc", name="FSWEP", url="https://x", last_hash="h",
            last_checked=dt.date(2026, 11, 3), last_fetch_ok=True, last_changed=None,
            change_excerpt=None, expected_open=None, expected_open_src=None,
        ),
    ]  # fmt: skip
    watch.append(
        ProgramWatch(
            program_id="rap", employer_id="government_of_canada", name="Research Affiliate Program", url="https://z",
            last_hash="h", last_checked=dt.date(2026, 11, 3), last_fetch_ok=True, last_changed=None,
            change_excerpt=None, expected_open=None, expected_open_src=None,
        )
    )  # fmt: skip
    watch[0] = watch[0].model_copy(update={"employer_id": "government_of_canada"})
    write_program_watch(watch, [], processed)
    meta = build(processed, out, employers, tmp_path / "none.jsonl", today=dt.date(2026, 11, 23))
    companies = {c["slug"]: c for c in json.loads((out / "companies.json").read_text())}
    assert list(companies) == ["acme", "government_of_canada", "zeta"]  # open first, then by name
    acme = companies["acme"]
    assert (acme["open_count"], acme["posting_ids"], acme["badge"]) == (1, ["a"], "open")
    assert acme["board_url"] == "https://jobs.lever.co/acme"
    assert (acme["window"]["start"], acme["window"]["end"]) == (9, 9)
    assert acme["basis"] == "from 3 postings, 2026"  # the first day's backlog is not a hiring date
    assert acme["window"]["months"][7] == 0
    assert companies["zeta"]["window"] is None and companies["zeta"]["badge"] == "quiet"
    goc = companies["government_of_canada"]
    assert goc["name"] == "Government of Canada"  # a known name, not whichever program came last
    assert goc["program_ids"] == ["fswep", "rap"]
    assert meta["counts"]["companies"] == 3


def test_hidden_company_and_its_postings_are_dropped(tmp_path: Path) -> None:
    processed, out, _ = setup(tmp_path)
    companies = write_companies(
        tmp_path / "companies.csv",
        {"id": "acme", "name": "Acme Corp", "board_type": "lever", "board_token": "acme"},
        {"id": "gone", "name": "Gone Inc", "show": "no", "board_type": "lever", "board_token": "gone"},
    )
    write_postings([posting("a"), posting("g", employer_id="gone")], processed / "postings.parquet")
    meta = build(processed, out, companies, tmp_path / "none.jsonl", today=dt.date(2026, 11, 23))
    assert [r["id"] for r in json.loads((out / "postings.json").read_text())] == ["a"]
    assert [c["slug"] for c in json.loads((out / "companies.json").read_text())] == ["acme"]
    assert meta["counts"]["employer_boards_tracked"] == 1 and meta["counts"]["companies"] == 1


def put_description(root: Path, description_hash: str, text: str) -> None:
    import gzip

    from pipeline.storage import description_path

    path = description_path(root, description_hash)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(gzip.compress(text.encode()))


def test_descriptions_written_for_open_postings_only(tmp_path: Path) -> None:
    processed, out, employers = setup(tmp_path)
    data_root, descriptions = tmp_path / "data-branch", tmp_path / "descriptions"
    write_postings(
        [
            posting("a", description_hash="ha"),
            posting("closed", description_hash="hc", status=Status.closed),
            posting("noresult", description_hash="hn", is_student_role=False),
        ],
        processed / "postings.parquet",
    )
    for h in ("ha", "hc", "hn"):
        put_description(data_root, h, f"<p>{h}</p><script>bad()</script>")
    descriptions.mkdir()
    (descriptions / "old-closed-id.html").write_text("<p>stale</p>")
    build(processed, out, employers, tmp_path / "none.jsonl", data_root=data_root, descriptions_dir=descriptions)
    assert sorted(p.name for p in descriptions.iterdir()) == ["a.html"]  # stale file deleted
    assert (descriptions / "a.html").read_text() == "<p>ha</p>"  # sanitised
    assert "description" not in (out / "postings.json").read_text().lower().replace("description_", "")


def test_descriptions_untouched_when_unchanged(tmp_path: Path) -> None:
    processed, out, employers = setup(tmp_path)
    data_root, descriptions = tmp_path / "data-branch", tmp_path / "descriptions"
    write_postings([posting("a", description_hash="ha")], processed / "postings.parquet")
    put_description(data_root, "ha", "<p>same</p>")
    build(processed, out, employers, tmp_path / "none.jsonl", data_root=data_root, descriptions_dir=descriptions)
    first = (descriptions / "a.html").stat().st_mtime_ns
    build(processed, out, employers, tmp_path / "none.jsonl", data_root=data_root, descriptions_dir=descriptions)
    assert (descriptions / "a.html").stat().st_mtime_ns == first


def test_missing_description_is_skipped_not_fatal(tmp_path: Path) -> None:
    processed, out, employers = setup(tmp_path)
    data_root, descriptions = tmp_path / "data-branch", tmp_path / "descriptions"
    write_postings(
        [posting("a", description_hash="ha"), posting("b", description_hash="hb")], processed / "postings.parquet"
    )
    put_description(data_root, "hb", "<p>b</p>")  # "ha" has no file
    build(processed, out, employers, tmp_path / "none.jsonl", data_root=data_root, descriptions_dir=descriptions)
    assert sorted(p.name for p in descriptions.iterdir()) == ["b.html"]
    assert {r["id"] for r in json.loads((out / "postings.json").read_text())} == {"a", "b"}  # both still listed


def test_no_data_root_leaves_descriptions_alone(tmp_path: Path) -> None:
    processed, out, employers = setup(tmp_path)
    descriptions = tmp_path / "descriptions"
    descriptions.mkdir()
    (descriptions / "keep.html").write_text("<p>keep</p>")
    write_postings([posting("a", description_hash="ha")], processed / "postings.parquet")
    build(processed, out, employers, tmp_path / "none.jsonl", descriptions_dir=descriptions)
    assert [p.name for p in descriptions.iterdir()] == ["keep.html"]


def test_missing_data_checkout_does_not_delete_descriptions(tmp_path: Path) -> None:
    processed, out, employers = setup(tmp_path)
    descriptions = tmp_path / "descriptions"
    descriptions.mkdir()
    (descriptions / "a.html").write_text("<p>keep</p>")
    write_postings([posting("a", description_hash="ha")], processed / "postings.parquet")
    build(
        processed,
        out,
        employers,
        tmp_path / "none.jsonl",
        data_root=tmp_path / "no-such-checkout",
        descriptions_dir=descriptions,
    )
    assert (descriptions / "a.html").read_text() == "<p>keep</p>"


def test_researched_months_win_and_are_labelled(tmp_path: Path) -> None:
    processed, out, _ = setup(tmp_path)
    companies = write_companies(
        tmp_path / "companies.csv",
        {
            "id": "acme", "name": "Acme", "board_type": "lever", "board_token": "acme", "hiring_months": "Sep-Oct",
            "hiring_note": "Summer roles post in September.", "hiring_source": "https://acme.com/students",
            "website": "https://acme.com", "careers_url": "https://acme.com/jobs", "notes": "INTERNAL ONLY",
        },
        {"id": "nodata", "name": "No Data Co", "hiring_months": "Nov-Jan"},  # no board, no postings
        {"id": "plain", "name": "Plain", "board_type": "ashby", "board_token": "plain"},
    )  # fmt: skip
    write_postings(
        [posting(f"m{i}", first_seen=dt.date(2026, 3, 2 + i)) for i in range(5)], processed / "postings.parquet"
    )
    build(processed, out, companies, tmp_path / "none.jsonl", today=dt.date(2026, 11, 23))
    by_slug = {c["slug"]: c for c in json.loads((out / "companies.json").read_text())}
    acme = by_slug["acme"]
    assert acme["window"]["source"] == "researched"  # the five March postings do not override it
    assert (acme["window"]["start"], acme["window"]["end"]) == (9, 10)
    assert acme["basis"] == "Researched"
    assert (acme["hiring_note"], acme["hiring_source"]) == (
        "Summer roles post in September.",
        "https://acme.com/students",
    )
    assert (acme["website"], acme["careers_url"]) == ("https://acme.com", "https://acme.com/jobs")
    nodata = by_slug["nodata"]
    assert (nodata["window"]["start"], nodata["window"]["end"], nodata["open_count"]) == (11, 1, 0)
    assert by_slug["plain"]["window"] is None and by_slug["plain"]["hiring_note"] == ""
    assert "INTERNAL ONLY" not in (out / "companies.json").read_text()  # notes are never published
    assert nodata["badge"] == "quiet"  # inside its window on Nov 23 with nothing open
    build(processed, out, companies, tmp_path / "none.jsonl", today=dt.date(2026, 10, 15))
    soon = {c["slug"]: c["badge"] for c in json.loads((out / "companies.json").read_text())}
    assert soon["nodata"] == "soon"  # a month before Nov-Jan opens


def test_pay_work_auth_and_disclosures_reach_the_site(tmp_path: Path) -> None:
    processed, out, employers = setup(tmp_path)
    write_postings(
        [
            posting(
                "p", pay_min=34.0, pay_max=36.0, pay_period="hour", pay_currency="CAD", work_auth="citizen_pr",
                existing_vacancy=True, ai_screening=False,
                evidence={"pay": "$34-$36/hour CAD", "pay_context": "Pay is $34-$36/hour CAD.",
                          "work_auth": "Citizens only.",
                          "vacancy": "This posting is for an existing vacancy.", "role_type_field": "title"},
            ),
            posting("q"),
        ],
        processed / "postings.parquet",
    )  # fmt: skip
    build(processed, out, employers, tmp_path / "none.jsonl")
    rows = {r["id"]: r for r in json.loads((out / "postings.json").read_text())}
    p = rows["p"]
    assert (p["pay_min"], p["pay_max"], p["pay_period"], p["pay_currency"]) == (34.0, 36.0, "hour", "CAD")
    assert (p["work_auth"], p["existing_vacancy"], p["ai_screening"]) == ("citizen_pr", True, False)
    assert set(p["evidence"]) == {"pay", "pay_context", "work_auth", "vacancy"}  # internal keys stay out
    q = rows["q"]
    assert q["pay_min"] is None and q["work_auth"] is None and q["existing_vacancy"] is None


def test_older_parquet_without_fact_columns_still_builds(tmp_path: Path) -> None:
    from pipeline.build_site_data import FACT_FIELDS

    processed, out, employers = setup(tmp_path)
    write_postings([posting("a")], processed / "postings.parquet")
    table = pq.read_table(processed / "postings.parquet")
    pq.write_table(table.drop_columns(FACT_FIELDS), processed / "postings.parquet")
    build(processed, out, employers, tmp_path / "none.jsonl")
    [row] = json.loads((out / "postings.json").read_text())
    assert all(row[f] is None for f in FACT_FIELDS)


def test_history_reposts_typical_days_and_new_today(tmp_path: Path) -> None:
    from pipeline.build_site_data import normalise_title

    assert normalise_title("Software Developer Co-op (Summer 2026, 4 months)") == normalise_title(
        "Software Developer Co-op - Fall 2027 - 8-month term"
    )
    processed, out, employers = setup(tmp_path)
    d = dt.date
    write_postings(
        [
            # The first day the board was read: a backlog, left out of the typical days.
            posting("backlog", title="Old", first_seen=d(2026, 1, 1), last_seen=d(2026, 3, 1), status=Status.closed),
            posting("c1", title="Data Co-op (Summer 2026)", first_seen=d(2026, 2, 1), last_seen=d(2026, 2, 10),
                    status=Status.closed),
            posting("c2", title="Data Co-op Fall 2026", first_seen=d(2026, 6, 1), last_seen=d(2026, 6, 20),
                    status=Status.closed),
            posting("c3", title="Platform", first_seen=d(2026, 8, 1), last_seen=d(2026, 8, 30), status=Status.closed),
            posting("open", title="Data Co-op (Summer 2027)", first_seen=d(2026, 12, 6), last_seen=d(2026, 12, 6)),
        ],
        processed / "postings.parquet",
    )  # fmt: skip
    run_log = tmp_path / "run_log.jsonl"
    run_log.write_text(json.dumps({"command": "fetch-postings", "day": "2026-12-06"}) + "\n")
    meta = build(processed, out, employers, run_log, today=d(2026, 12, 6))
    [p] = json.loads((out / "postings.json").read_text())
    assert p["reposts"] == {"count": 2, "since": "2026-02-01"}
    [company] = json.loads((out / "companies.json").read_text())
    assert company["typical_open"] == {"days": 20, "closed": 3}  # median of 10, 20 and 30 days
    assert meta["counts"]["new_today"] == 1


def test_typical_days_need_three_closed_postings(tmp_path: Path) -> None:
    processed, out, employers = setup(tmp_path)
    d = dt.date
    write_postings(
        [
            posting("first", first_seen=d(2026, 1, 1), last_seen=d(2026, 1, 1), status=Status.closed),
            posting("c1", title="A", first_seen=d(2026, 2, 1), last_seen=d(2026, 2, 10), status=Status.closed),
            posting("c2", title="B", first_seen=d(2026, 3, 1), last_seen=d(2026, 3, 10), status=Status.closed),
        ],
        processed / "postings.parquet",
    )  # fmt: skip
    build(processed, out, employers, tmp_path / "none.jsonl")
    [company] = json.loads((out / "companies.json").read_text())
    assert company["typical_open"] is None
    assert all(p["reposts"] is None for p in json.loads((out / "postings.json").read_text()))


def test_build_writes_calendar_feeds_next_to_the_data(tmp_path: Path) -> None:
    processed, out, employers = setup(tmp_path)
    build(processed, out, employers, tmp_path / "none.jsonl", today=dt.date(2026, 12, 6))
    for name in ("programs", "hiring-windows"):
        text = (tmp_path / "calendar" / f"{name}.ics").read_bytes().decode()
        assert text.startswith("BEGIN:VCALENDAR\r\n") and "DTSTAMP" not in text  # no events, no clock
    assert (tmp_path / "feed.xml").read_text().startswith('<?xml version="1.0"')


def test_season_stats(tmp_path: Path) -> None:
    processed, out, employers = setup(tmp_path)
    d = dt.date
    write_postings(
        [
            posting("backlog", first_seen=d(2026, 10, 1)),  # first day the board was read
            posting("a", first_seen=d(2026, 11, 2), pay_min=30.0, pay_max=40.0, pay_period="hour", pay_currency="CAD",
                    work_auth="citizen_pr", existing_vacancy=True),
            posting("b", first_seen=d(2026, 11, 4), pay_min=20.0, pay_max=20.0, pay_period="hour"),
            posting("c", first_seen=d(2026, 11, 10), status=Status.closed, pay_min=50.0, pay_max=50.0,
                    pay_period="hour", track=Track.software),
            posting("usd", first_seen=d(2026, 11, 10), pay_min=60.0, pay_max=60.0, pay_period="hour",
                    pay_currency="USD"),
            posting("other_co", employer_id="hidden", first_seen=d(2026, 11, 10)),  # not on the site
        ],
        processed / "postings.parquet",
    )  # fmt: skip
    build(processed, out, employers, tmp_path / "none.jsonl")
    s = json.loads((out / "stats.json").read_text())
    assert (s["since"], s["postings"], s["open"]) == ("2026-10-01", 5, 4)
    assert s["weekly"] == [{"week": "2026-11-02", "n": 2}, {"week": "2026-11-09", "n": 2}]  # backlog left out
    assert s["pay_stated"] == 4 and s["pay_hourly_n"] == 3  # the USD posting doesn't count as Canadian pay
    assert s["pay_hourly_median"] == 35.0  # midpoints 35, 20 and 50
    assert s["pay_by_track"] == []  # no field has 3 postings with pay
    assert s["work_auth"] == [{"key": "citizen_pr", "n": 1}]
    assert s["top_companies"] == [{"key": "acme", "name": "Acme Corp", "n": 5}]
    assert s["terms"] == [{"key": "Summer 2027", "n": 5}]


def test_tracked_since_and_last_fetch(tmp_path: Path) -> None:
    processed, out = tmp_path / "processed", tmp_path / "out"
    companies = write_companies(
        tmp_path / "companies.csv",
        {"id": "acme", "name": "Acme Corp", "board_type": "greenhouse", "board_token": "acme"},
        {"id": "bank", "name": "Big Bank", "board_type": "workday", "board_token": "tmx.wd3.TMX_Careers"},
    )
    write_postings(
        [
            posting("a", first_seen=dt.date(2026, 11, 2)),
            posting("senior", is_student_role=False, title="Senior Engineer", first_seen=dt.date(2026, 10, 29)),
        ],
        processed / "postings.parquet",
    )
    run_log = tmp_path / "run_log.jsonl"
    run_log.write_text(
        '{"command": "fetch-postings", "day": "2026-11-02", "boards": 2, "failed": []}\n'
        '{"command": "fetch-postings", "day": "2026-11-03", "boards": 2,'
        ' "failed": ["workday/tmx.wd3.TMX_Careers: stopped: HTTP 429"]}\n'
    )
    meta = build(processed, out, companies, run_log, today=dt.date(2026, 11, 3))
    rows = {c["slug"]: c for c in json.loads((out / "companies.json").read_text())}
    assert rows["acme"]["tracked_since"] == "2026-10-29"  # any role counts: the board was read that day
    assert rows["bank"]["tracked_since"] is None
    assert meta["last_fetch"] == {"day": "2026-11-03", "boards": 2,
                                  "failed": [{"employer": "Big Bank", "error": "HTTP 429"}]}  # fmt: skip


def test_a_stopped_source_is_not_counted_as_a_board_we_read(tmp_path: Path) -> None:
    companies = write_companies(
        tmp_path / "companies.csv",
        {"id": "acme", "name": "Acme Corp", "board_type": "greenhouse", "board_token": "acme"},
        {"id": "bank", "name": "Big Bank", "board_type": "workday", "board_token": "tmx.wd3.TMX_Careers"},
    )
    out = tmp_path / "out"
    meta = build(tmp_path / "processed", out, companies, tmp_path / "none.jsonl")
    assert meta["counts"]["employer_boards_tracked"] == 1
    rows = {c["slug"]: c for c in json.loads((out / "companies.json").read_text())}
    assert rows["bank"]["board_url"] == "https://tmx.wd3.myworkdayjobs.com/TMX_Careers"  # still linked for students


def test_skills_come_from_published_descriptions_only(tmp_path: Path) -> None:
    processed, out, employers = setup(tmp_path)
    data_root, descriptions = tmp_path / "data-branch", tmp_path / "descriptions"
    write_postings(
        [
            posting("read", description_hash="h1"),
            posting("none", description_hash="h2"),
            posting("notext", description_hash="missing"),
            posting("feed", description_hash="h1", source=Source.deloitte),
        ],
        processed / "postings.parquet",
    )
    put_description(data_root, "h1", "<ul><li>Python</li><li>SQL</li></ul>")
    put_description(data_root, "h2", "<p>Join our team.</p>")
    build(processed, out, employers, tmp_path / "none.jsonl", data_root=data_root, descriptions_dir=descriptions)
    skills = {p["id"]: p["skills"] for p in json.loads((out / "postings.json").read_text())}
    assert skills == {"read": ["SQL", "Python"], "none": [], "notext": None, "feed": None}


def test_adzuna_listings_get_their_own_file_and_no_count(tmp_path: Path) -> None:
    processed, out, employers = setup(tmp_path)
    data_root = tmp_path / "data-branch"
    (data_root / "adzuna").mkdir(parents=True)
    listing = {"id": "1", "title": "Data Intern", "company": "Maple", "url": "https://www.adzuna.ca/land/ad/1"}
    (data_root / "adzuna" / "latest.json").write_text(json.dumps({"fetched_on": "2027-01-01", "listings": [listing]}))
    meta = build(processed, out, employers, tmp_path / "none.jsonl", today=dt.date(2027, 1, 2), data_root=data_root)
    assert json.loads((out / "adzuna.json").read_text()) == [listing]
    assert json.loads((out / "postings.json").read_text()) == []
    assert meta["counts"]["open_student_postings"] == 0  # ADR 0015: never counted
    assert "adzuna" not in json.dumps(meta)
