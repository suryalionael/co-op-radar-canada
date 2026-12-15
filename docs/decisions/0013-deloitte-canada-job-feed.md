# 0013: Deloitte Canada from its published job feed

- **Status:** Accepted 2026-12-15 (proposed by Ei Htoo Khaing 2026-12-11)
- **Date:** 2026-12-11
- **Deciders:** Lionael Surya
- **Related:** [0004](0004-forbidden-sites-link-outs-only.md), [0010](0010-company-sheet-and-published-descriptions.md), [0012](0012-workday-employer-by-employer.md)

## Context

Deloitte Canada is on program watch only (`deloitte_ca_students`). It has no Greenhouse, Lever, Ashby or approved Workday board, so the radar has none of its postings.

On December 10, 2026, Deloitte posted its 2027 student and new-grad roles. Program watch didn't catch it, because Deloitte's students page didn't change. The jobs live on careers.deloitte.ca, an SAP SuccessFactors career site the radar doesn't read. PR 48 added a manual note to cover this one case. This ADR asks whether the radar should read the postings themselves.

### What the checks found (December 11, 2026)

**robots.txt** (careers.deloitte.ca/robots.txt):
- `User-agent: *` disallows only `/applybutton/`, `/talentcommunity/`, `/mobile/talentcommunity/`, `/emailsubscribe/`, `/email/image/`, `/services/`, `/preapply/`, `/error`, `/unsubscribe/` and `/reset/`.
- `/sitemap.xml`, `/search/` and `/job/` are allowed.
- There is no `Sitemap:` line.

**The job feed** (`/sitemap.xml`): despite the name, it is an RSS 2.0 feed with Google Base fields, listing every open job in one file (about 9.8 MB).
- It had 635 items. Each item has:
  - `title`, with the location in brackets;
  - `link`, the job page;
  - `guid` / `g:id`;
  - `g:employer` ("Deloitte");
  - `g:location`;
  - `g:expiration_date`;
  - the full `description` as HTML.
- There is no posting date in the feed.
- 42 items had "2027" in the title, 16 of which say intern or co-op. The feed has one item per location, and some roles are listed in both English and French.
- The feed's `link` and `g:id` (for example `/1457358100/`) are not the same as the req ID shown on the search page (for example `136289-en_US`).

**Job pages** (`/job/...`): server-rendered HTML, readable without running scripts.
- Each shows "Posting Start Date", "Job Type" (for example Co-op/Intern or New Graduate), "Work Model", the reference code and "All Available Locations".
- There is no `JobPosting` JSON-LD, only `itemprop="title"` and `itemprop="description"`.

**The search page** (`/search/`) fills in its results with scripts, so the raw HTML holds no job list. We don't need it, because the feed covers the same jobs.

**Terms:** the careers site's footer links "Terms of use" to deloitte.com/ca/en/legal/legal.html.
- It has no clause on robots, spiders, scraping, crawling or data mining.
- What it does say, verbatim: "you are authorized to view, copy, print, and distribute (but not modify) the content on this Website; provided that (i) such use is for informational, noncommercial purposes only, and (ii) any copy of the content that you make must include the copyright notice…" It also says: "You are not authorized to copy or use any software, proprietary processes, or technology embodied or described in this Website."
- Not checked: whether SAP SuccessFactors has its own terms that apply to the career site's host.

## Proposed decision

Add Deloitte Canada as a single-employer source that reads its published feed.

1. Fetch `https://careers.deloitte.ca/sitemap.xml` **once a day** in the existing daily job: one request for all jobs.
2. Keep items whose title looks like a student role or names a season, using the same title filter as Workday in ADR 0012.
3. For each **new** student item only, fetch its job page once to read "Posting Start Date" and "Job Type". Limit this to 150 a day with the usual one-second pause.
4. Never fetch any path that `robots.txt` disallows, and never `/applybutton/`, `/preapply/` or `/services/`.
5. Stop for the day on any 403 or 429, and flag it for review. Stop for good if Deloitte asks.
6. Use the honest project User-Agent, with no proxies or disguises.
7. Merge the per-location items into one posting per role, keyed by title without the location, and list all its provinces.

### What we publish

Same rules as Workday (ADR 0012), because the terms allow copying only without changes and with the copyright notice:
- Publish the extracted facts (term, duration, province, job type, posting date) and the short evidence sentence behind each one, with a link to Deloitte's job page.
- Do **not** publish the full description. Keep it raw on the `data` branch for re-extraction only.

## Implementation, if approved

- New `pipeline/sources/deloitte_feed.py`, a feed reader (not a general SuccessFactors source).
  - The host is fixed to `careers.deloitte.ca`, so no sheet edit can point it anywhere else.
  - A new `Source` value is added to `pipeline/models.py`.
- In the company sheet, the `deloitte_canada` row gets the new source and board token `careers.deloitte.ca`.
- `deloitte_ca_students` stays on program watch.
- Tests use a small saved feed and job page as fixtures. No live calls in tests.
- `docs/sources.md` gets a new row. The About page lists Deloitte under employers read from their own site.

## Open questions for Lio

1. Is "informational, noncommercial" use covered? The radar is free and public, but this is your call.
2. Should we check SuccessFactors' terms for the career host first, the way ADR 0012 checked Workday's?
3. Should other SuccessFactors employers be handled the same way, one by one? Scotiabank was found on SuccessFactors in ADR 0012. Canada Life is excluded because its terms forbid scraping.

## Consequences

- Deloitte's 2027 intern and co-op roles would show as postings, with term, province and dates, not only as a program-watch note.
- It adds one request a day plus a few job pages when new student roles appear.
- It sets a pattern of feed readers for single employers, so each new one still needs its own ADR and its own terms check.

## As built (2026-12-15)

`pipeline/sources/deloitte.py`, board type `deloitte`, token `careers.deloitte.ca` (fixed). Differences from the proposal:

- **No job pages are fetched.** Each item's description opens with a header that already gives the job type, the
  reference code and every location (English: "Job Type", "Reference code", "All Available Locations"; French: "Type de
  poste", "Numéro de demande", "Emplacements additionnels"). The feed is the only request: one a day.
- **One posting per reference code.** Multi-location roles are already one item, with all locations in the header. The
  English and French copies of a role share the reference code, so they become one posting with the English title and
  link. A role posted only in French is kept in French.
- **Deloitte's job type decides what counts.** "Co-op/Intern" and "Stagiaire en alternance/stagiaire" are kept; "New
  Graduate", secondments and the "Student talent community" item are not. On 2026-12-15 the feed had 647 items and 22
  co-op or intern roles.
- No posting date is read, so the site dates each posting by the day it was first seen, as for every other source.
