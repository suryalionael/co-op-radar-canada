# Six Differentiators Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship the six ideas Lio approved on Dec 6: (1) pay, citizenship and disclosure facts from the posting, (2) a "fits my school" filter, (3) calendar feeds, (4) posting-history signals, (5) saved jobs and an application tracker, (6) a season report.

**Architecture:** Facts come from the posting text through new rule-based extractors that keep the exact words as evidence, like term and length do today. History, calendar and stats are computed by `pipeline/build_site_data.py` into static files the site reads. Saved jobs and the school filter run in the browser only. No new data source is fetched: school term rules are researched by hand and cited, like the companies' hiring months.

**Tech Stack:** Python 3.12 (pydantic, DuckDB, pyarrow), Next.js 16 static export, Tailwind v4, Azure SQL warehouse (new columns only).

**Spec:** This plan's "Design" section below, from the conversation of Dec 6 (ideas 1–6).

## Design

1. **Posting facts.**
   - **Pay:** extract `{min, max, period: hour|week|month|year, currency: CAD|null, evidence}`. Ignore ranges stated only in USD. When a posting gives a US range and a Canada range, keep the Canada range. Reject implausible amounts. Show it as a chip ("$34–36/h"), with a "Pay stated" filter.
   - **Work authorisation:** one of `citizen_pr`, `clearance`, `no_sponsorship` or `export_control`, each with its quote. Equal-opportunity lists that mention "citizenship" never count.
   - **Ontario disclosures:** `existing_vacancy` and `ai_screening`, each true, false or unknown, with a quote.
   - **Filters:** "Pay stated", and "Open to international students", which hides `citizen_pr` and `clearance`. No visa sponsorship does not hide a posting, because co-op students hold co-op work permits; it gets a label only.
   - **Azure OpenAI fallback:** deferred. Measure the rule-based misses first; it needs its own plan, a spending cap and a check that the student subscription allows it.
2. **Fits my school.**
   - `site/lib/schools.ts` lists a few schools, each with allowed lengths, term start months, what "Spring" means there, and a source link.
   - **A posting fits** when every stated fact allows it:
     - one of its lengths is allowed, or no length is stated;
     - it starts in an allowed month, or the month before, or no dates are stated;
     - an ambiguous "Spring" resolves to an allowed term.
   - The chosen school is remembered in localStorage and the URL (`school=`).
3. **Calendar feeds.** Static `site/public/calendar/programs.ics`: one all-day event per program's expected opening. Static `site/public/calendar/hiring-windows.ics`: one yearly event per company hiring window. Both are deterministic. The Programs and Companies pages link to them (subscribe and download).
4. **History signals.**
   - **Per open posting:** `reposts` = how many earlier postings at the same company had the same normalised title, and the first time it appeared.
   - **Per company:** `typical_days_open` = the median days a closed student posting stayed up. Needs at least 3 closed postings, and skips the day the board was first read.
   - **In meta:** `new_today`.
5. **Saved jobs and tracker.**
   - Bookmark button on each row and on the job page.
   - A `/saved/` page with status (Saved, Applied, Interview, Offer, Rejected), remove, and CSV export.
   - Data lives in the browser only (localStorage, with a snapshot of title, company and URL, so closed postings stay listed).
6. **Season report.**
   - The pipeline writes `stats.json`, computed only from data:
     - new postings per week, excluding each board's first-read backlog;
     - counts by term, length, province and track;
     - pay coverage and the median CAD hourly pay by track (at least 3 postings);
     - work-authorisation and disclosure counts;
     - the 10 companies with the most postings.
   - A `/season/` page shows it with simple bars.

## Global Constraints

- Never invent numbers; every count on the site comes from the data, and medians need n ≥ 3.
- Every extracted fact keeps the posting's exact words (`evidence[...]`); unknown stays unknown.
- No new fetched source; school rules carry their source links.
- Commits authored by Lio, no co-author trailer (CLAUDE.md).
- Checks before push: `ruff check .`, `ruff format --check .`, `mypy pipeline`, `pytest -q`, `cd site && npm run typecheck && npm run build`.
- UI follows the existing Timetable design (`.impeccable/surfaces/`), 44px touch targets, works at 360px.

## Review Focus

- A US-only pay range on a Canada posting must not be shown as Canadian pay (test in Task 1).
- An equal-opportunity line listing "citizenship" must not mark a posting citizens-only (test in Task 2).
- "This posting is not for an existing vacancy" must read as false, not true (test in Task 3).
- Old Parquet files without the new columns must still build (DEFAULTS test in Task 4).
- localStorage that throws (private mode) must not break the board or the saved page (guarded in Task 8).

---

### Task 1: Pay extractor

**Files:** Create `pipeline/extract/pay.py`, test `tests/test_extract_pay.py`.

**Interfaces:** Produces `extract_pay(text: str) -> Pay | None`; `Pay(min: float, max: float, period: str, currency: str | None, evidence: str)` (frozen dataclass).

- [ ] Tests:
  - "The pay range for this role is between $55-70 CAD / hour" gives (55, 70, hour, CAD).
  - "$23.33 - $35.18 (Currency i.e. “CDN”) per hour" gives (23.33, 35.18, hour, CAD).
  - A US range plus a Canada range keeps the Canada range.
  - "$60 USD" alone gives None.
  - "$70,000 – $85,000 per year" gives (70000, 85000, year, None).
  - "$5-10 per hour" gives None (implausible).
  - "$65k-$80k annually" gives (65000, 80000, year, None).
  - Text with no money gives None.
- [ ] Implement:
  - One regex finds amount ranges and single amounts with an optional currency before or after.
  - Look for the period within 40 characters after the amounts, or earlier in the same sentence ("hourly", "annual", "salary").
  - Plausible bounds: hour 12–150, week 500–6000, month 2000–25000, year 25000–300000.
  - Prefer CAD over no currency; drop USD.
- [ ] Run pytest, commit "Pipeline: read stated pay from the posting".

### Task 2: Work authorisation extractor

**Files:** Create `pipeline/extract/work_auth.py`, test `tests/test_extract_work_auth.py`.

**Interfaces:** `extract_work_auth(text: str) -> tuple[str | None, str | None]` returns (kind, evidence). Kinds in precedence order: `citizen_pr`, `clearance`, `no_sponsorship`, `export_control`.

- [ ] Tests:
  - "Applicants must be Canadian citizens or permanent residents" gives citizen_pr.
  - "must be able to obtain a Reliability Status security clearance" gives clearance.
  - "visa sponsorship or support is unavailable for this role" gives no_sponsorship.
  - "offer may be contingent upon your citizenship/permanent residency status ... U.S. Commerce" gives export_control.
  - The EEO line "without discrimination because of race, ancestry, place of origin, colour, ethnic origin, citizenship" gives None.
  - A line about United States work authorization and H-1B sponsorship gives None (US only).
- [ ] Implement with sentence-level regexes; skip sentences that mention United States, U.S. or H-1B for `no_sponsorship`.
- [ ] Commit "Pipeline: read citizenship, clearance and sponsorship requirements".

### Task 3: Ontario disclosures extractor

**Files:** Create `pipeline/extract/disclosures.py`, test `tests/test_extract_disclosures.py`.

**Interfaces:** `extract_disclosures(text: str) -> Disclosures(existing_vacancy: bool | None, vacancy_evidence: str | None, ai_screening: bool | None, ai_evidence: str | None)`.

- [ ] Tests:
  - "This posting is for an existing vacancy." gives True.
  - "This job posting is for an open vacancy." gives True.
  - "This posting represents an active, future internship vacancy" gives True.
  - "This posting is not for an existing vacancy" gives False.
  - "we are building a pipeline for future vacancies" gives False.
  - "the company utilizes artificial intelligence to screen applicants" gives ai True.
  - "We do not use AI to screen applications" gives ai False.
  - "You will build artificial intelligence models" gives ai None.
- [ ] Implement; negative patterns are checked before positive ones.
- [ ] Commit "Pipeline: read Ontario vacancy and AI-screening disclosures".

### Task 4: Wire facts through pipeline, site data and warehouse

**Files:** Modify `pipeline/models.py` (Posting adds `pay_min: float | None`, `pay_max`, `pay_period: str | None`, `pay_currency`, `work_auth: str | None`, `existing_vacancy: bool | None`, `ai_screening: bool | None`), `pipeline/extract/__init__.py` (evidence keys `pay`, `pay_context`, `work_auth`, `vacancy`, `ai_screening`), `pipeline/postings.py` (schema), `pipeline/build_site_data.py` (POSTING_FIELDS, DEFAULTS as NULL, evidence keys passed through), `pipeline/warehouse.py` and `cloud/sql/schema.sql` (ALTER … ADD when the column is missing). Tests in `tests/test_build_site_data.py`, `tests/test_warehouse.py`.

- [ ] Tests:
  - The site postings carry `pay_min` and the `pay` evidence.
  - An old parquet without the columns builds with nulls.
  - The warehouse row has the new columns in order.
- [ ] Commit "Pipeline: publish pay, work authorisation and disclosures".

### Task 5: Site shows the facts and filters on them

**Files:** `site/lib/types.ts`, `site/lib/format.ts` (`formatPay(p)`, `WORK_AUTH_LABELS`), `site/components/JobRow.tsx` (pay under title meta), `site/components/JobBoard.tsx` (filters `pay=1`, `intl=1` in More filters plus a "Pay stated" shortcut), `site/app/jobs/[id]/page.tsx` (rows in "What the posting says" with EvidenceQuote), `site/sample-data/postings.json` (a few sample values).

- [ ] typecheck and build pass; check the board and a job page at 360px and 1280px with a screenshot.
- [ ] Commit "Site: pay, work authorisation and disclosures on jobs, with filters".

### Task 6: History signals

**Files:** `pipeline/build_site_data.py` (`posting_history(con, processed) -> tuple[dict[str, dict], dict[str, int]]` gives reposts per open id and typical_days_open per employer; `normalise_title(title) -> str`), meta `new_today`. Site: job page note, company page note, board header count. Tests in `tests/test_build_site_data.py`.

- [ ] Tests:
  - Two closed postings with the same normalised title before an open one give `reposts == {"count": 2, "since": first}`.
  - The median days open uses only closed postings, skips the first-read day and needs at least 3.
  - `new_today` counts first_seen equal to the postings data day.
- [ ] Commit pipeline, then site.

### Task 7: Calendar feeds

**Files:** Create `pipeline/calendar_feed.py` (`programs_ics(programs, site_url, stamp) -> str`, `windows_ics(companies, site_url, stamp, today) -> str`). `build()` writes `site/public/calendar/*.ics`. Site links on Programs and Companies. Tests in `tests/test_calendar_feed.py`.

- [ ] Tests:
  - Output has CRLF line endings, BEGIN/END VCALENDAR and stable UIDs.
  - Text is escaped (`,` `;` `\n`).
  - Long lines fold at 75 octets.
  - A yearly RRULE appears for windows.
  - The same input gives the same bytes.
- [ ] Commit.

### Task 8: Saved jobs and tracker

**Files:** Create `site/lib/saved.ts` (`useSaved()`, `setStatus(p, status)`, `remove(id)`, try/catch around storage), `site/components/SaveButton.tsx`, `site/app/saved/page.tsx` (+ client `SavedList.tsx`). Modify JobRow, the job page and Nav.

- [ ] Build; check save, reload, status change, CSV export and remove in Playwright.
- [ ] Commit.

### Task 9: Fits my school

**Files:** Create `site/lib/schools.ts` (`SCHOOLS: School[]`, `fitsSchool(p, s): boolean`). Modify JobBoard (select in the main filter row, `school=` in the URL and localStorage) and the job page (resolve "Spring").

- [ ] Build; check that Waterloo hides a 12-month-only posting and keeps an unstated one.
- [ ] Commit.

### Task 10: Season report

**Files:** `pipeline/build_site_data.py` (`build_stats(con, processed, companies) -> dict` writes `stats.json`), `site/app/season/page.tsx`, Nav. Tests in `tests/test_build_site_data.py`.

- [ ] Tests: weekly counts skip the backlog day; the pay median needs n ≥ 3; the top 10 is ordered.
- [ ] Commit pipeline, then site.

### Task 11: Docs

README ideas table, About page (alerts, saved jobs, school filter, calendar, season page), `docs/sources.md` (school pages are cited research, not fetched).
