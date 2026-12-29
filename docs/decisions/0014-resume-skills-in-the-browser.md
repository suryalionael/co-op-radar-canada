# 0014: Resumes are read in the browser, and postings list the skills they name

- **Status:** Accepted
- **Date:** 2026-12-23
- **Deciders:** Lionael Surya
- **Related:** [0010](0010-company-sheet-and-published-descriptions.md), [0012](0012-workday-employer-by-employer.md), [0013](0013-deloitte-canada-job-feed.md); design in [`docs/superpowers/specs/2026-12-23-check-my-fit-design.md`](../superpowers/specs/2026-12-23-check-my-fit-design.md)

## Context

Students want to know how a posting compares with their resume and which skill to work on next. The site is a static export with no backend, and a resume is personal data we don't want to hold.

## Decision

**The resume stays on the student's device.** `/fit/` reads a PDF or pasted text in the browser and keeps only the names of the skills found, in `localStorage`. The resume, its text and its skills are never sent anywhere. Links to matched postings are not prefetched, because those requests would tell the server which postings matched.

**Postings list the skills they name.** The site-data build reads each published description and adds `skills` to `postings.json`. `null` means we have no published text; an empty list means none were found.

**One dictionary, two readers.** `site/lib/skills.json` holds 99 skills. The pipeline (`pipeline/extract/skills.py`) and the browser (`site/lib/skills.ts`) both use it, and both test suites run `tests/fixtures/skill_cases.json`.

**Counts, not scores.** The site says "4 of 5 skills" and "you don't list yet", never a percentage or "you lack". A posting needs at least 3 named skills to be compared, and a field needs at least 15 readable open postings before its skills are ranked.

**One new dependency:** `pdfjs-dist` (Apache-2.0), pinned, served from our own site and downloaded only when a student picks a file.

## Consequences

- On 2026-12-23, 68 of 154 open postings had a published description and 50 named at least 3 skills. Only Software and ML / AI had enough readable postings to rank. The page states the day's own counts.
- The dictionary's accuracy has not been measured against human labels, and the page says skills can be missed.
- A posting that says "Python or Java" names both, so a skill shown as missing isn't always required. The page says so.
- **Open question:** ADRs 0012 and 0013 let us publish facts read from Workday and Deloitte text we store but don't show. Neither lists skills among those facts. Reading skills from that text would need an amendment, so those postings stay `null` for now.
