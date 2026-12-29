# Check my fit

Status: approved by Lio in conversation, 2026-12-23

## Why

Co-op Radar says what is open. It doesn't help a student see how a posting compares with their own
resume, or which skill comes up most in the roles they want. The skills gap analyzer project
(luislimon12/skills_gap_analyzer) showed the idea works on job text. This brings the idea to Radar's
students without that project's server, database or stored resumes.

## Goals

1. A page, `/fit/`, where a student uploads a PDF resume or pastes its text, corrects the skills we
   found, and sees which skills open postings name that they don't list.
2. Each job page shows how many of the skills that posting names the student has listed.
3. The resume never leaves the device.

## Non-goals

- Word files, accounts, AI-written advice, course suggestions.
- Changes to the Analytics site or to the skills gap analyzer repo. No code is copied from the
  analyzer, so its MIT notice isn't needed; a courtesy message to its team is Lio's call.
- New track or term rules from the `analytics-accuracy` branch. Only its skill reader is used.

## Anti-goals (a failure even if it works)

- A resume, its text or its skills being sent anywhere, including in a URL or an analytics event.
- A fit percentage, or wording that says a student lacks a skill. We know only what they listed.
- A confident answer from thin data.

## What the student sees

```
YOUR SKILLS    Python ×   SQL ×   Git ×   + Add                Clear
Read on this device. Your resume is never uploaded.

SOFTWARE · 27 postings we could read
You don't list yet     C++   13 of 27
                       Java   8 of 27

BEST MATCHES
Data Co-op · Acme      4 of 5 skills
  Have: Python, SQL, Git, Excel    Missing: Tableau
```

The numbers are an illustration. A job page shows the same "4 of 5 skills" line with its two lists.

## Rules

- **Skills** come from one dictionary of 99 names. A skill is "named" by a posting, never "required":
  a posting that says "Python or Java" names both, and the page says so.
- **Readable posting:** its description is published on the site. Others have `skills: null`, which
  is different from `[]` (read, none found).
- **Match:** shown only when the posting names at least 3 skills. Otherwise a student with skills
  listed sees "Not enough skill detail to compare".
- **Track gaps:** shown only with at least 15 readable open postings in the track. Otherwise the page
  gives the count and says it is too few to rank. Up to 8 skills, most named first, always "n of N".
- **Best matches:** up to 10, by share of skills listed, then number listed, then newest.
- **Saved data:** skill names only, in `localStorage`. "Clear" removes them. The resume text is
  dropped as soon as the skills are read.
- **Files:** PDF only, 5 MB and 10 pages at most. A scanned, locked or damaged PDF gets a plain
  message and the paste box.

## Coverage, measured 2026-12-23

| Open postings | 154 |
|---|---|
| With a published description | 68 |
| Naming at least 3 skills, so they get a match | 50 |
| Tracks with 15 or more readable postings | Software (27), ML / AI (19) |

Of the 86 without a description, 57 are submissions, 27 are Deloitte's and 2 are Workday. Lio approved launching
with this coverage. The page shows today's numbers, computed from the data.

**Possible later step, not decided:** ADRs 0012 and 0013 keep the Workday and Deloitte text for
extraction and allow publishing facts read from it. Neither lists skills among those facts. Adding
them needs an ADR change, and would make up to 29 more postings readable.

## Approaches considered

- **In the browser, on Co-op Radar (chosen by Lio).** Private, free, and where students already are.
  It costs a second implementation of the matching in TypeScript.
- **Radar as a source for the analyzer's Streamlit app.** Quickest, but a separate app that needs
  hosting and keeps extracted skills for 30 days.
- **One combined codebase and database.** Most work, and ends Radar's $0 static setup.

How postings get their skills:

- **At site-data build, from the published description (chosen).** No change to the posting model,
  Parquet files or warehouse, and a new dictionary applies to every open posting on the next run.
- During extraction, as the branch does. Adds a stored column that goes stale when the dictionary
  changes, and would read Workday and Deloitte text without the decision above.

## How it stays consistent

The dictionary is one JSON file, `site/lib/skills.json`, read by Python and by the browser. Each skill has a
name and an `exact` pattern, an `any_case` pattern, or both, because browsers don't all support the
inline `(?i:...)` the branch uses. A shared file of cases runs in both test suites.

Checked before writing this: on the 68 published descriptions the converted patterns find the same
skills as the branch's reader, and Python and JavaScript agree on all 78 texts tried.

The patterns were written for postings. In resumes, "R" or "Go" at the start of a line or after a
bullet was missed, so the browser reads a resume twice: once with line breaks as spaces (for names that
wrap, such as "machine / learning") and once with line breaks and bullets as commas. It keeps both results.

The dictionary's precision hasn't been measured against human labels. The page and About page say the
list is made by simple rules and can miss things; no accuracy figure is given.

## Constraints

- Static export, no backend, $0. The PDF reader is served from our own site, never a CDN, and is
  downloaded only when a student picks a file.
- WCAG AA in light and dark, keyboard usable, works at 375px. Look follows `DESIGN.md`.

## Left to the builder

Exact layout and spacing within `DESIGN.md`, through the impeccable skill; component boundaries inside the page.
