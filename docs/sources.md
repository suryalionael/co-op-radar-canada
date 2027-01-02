# Sources

Every source the project reads, its terms, its status, and what is stored. A source is added here, with an ADR, before any code fetches from it (brief section 10).

| Source | Used for | Access | Status | Stored |
|---|---|---|---|---|
| Greenhouse job board API | Postings (v1) | `boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true`, public JSON | Approved | Posting metadata daily; each distinct description once (ADR 0002) |
| Lever postings API | Postings (v1) | `api.lever.co/v0/postings/{company}?mode=json`, public JSON | Approved | Same as Greenhouse |
| Ashby posting API | Postings (v1) | `api.ashbyhq.com/posting-api/job-board/{board}`, public JSON | Approved | Same as Greenhouse |
| Workday career sites, five employers (ADR 0012) | Postings | Each site's `siteMap.xml` and job pages (`JobPosting` JSON-LD); never `/wday/cxs/` | Stopped 2026-12-23: the sites refused us with HTTP 429 (ADR 0012) | Facts and evidence published; full description raw on the `data` branch only |
| Deloitte Canada job feed (ADR 0013) | Postings | `careers.deloitte.ca/sitemap.xml`, an RSS feed of every open job, once a day; no job pages | Approved | Same as Workday |
| Adzuna job search API (ADR 0015) | Listings in their own section, never counted | `api.adzuna.com/v1/api/jobs/ca/search`, free key in GitHub secrets, at most 4 calls a day; the adzuna.ca website is never read | Approved; live once the key is set | Title, company, location, posted date and Adzuna link, latest day only; no description, no salary |
| Curated internship list ([negarprh/Canadian-Tech-Internships-2027](https://github.com/negarprh/Canadian-Tech-Internships-2027)) | Seeding employers, recall check, platform breakdown (not postings) | `raw.githubusercontent.com`, two README files; no license, so read-only at run time (ADR 0007) | Approved for seeding and evaluation only | Raw copies gitignored; only aggregate counts and our own token lists committed |
| Student-program pages | Program watch (v1) | Public pages listed in `config/programs.yaml`; each URL verified by hand before it is watched | Approved | Main page text (boilerplate removed) daily on the `data` branch; a short excerpt of added lines on change |
| School co-op pages (work-term rules) | The "My school" filter: allowed lengths and start months | Read by hand; each school's page is linked in `site/lib/schools.ts`. Nothing is fetched by code | Cited research, like the companies' hiring months | The rules themselves, typed into `site/lib/schools.ts` |
| GitHub issue form | Submissions (v2) | Issues labelled `submission`, checked by `.github/workflows/submission.yml` | Live | Submitted fields after review |
| Reviewed submissions (`config/submissions.csv`) | Postings from employers the pipeline does not read: RBC, Scotiabank, Tangerine, plus one Deloitte internship its feed files under another job type | Rows entered by hand after review and listed on every daily run until their `until` date. RBC rows were checked by a person on RBC's site, or come from the link only; the pipeline reads no RBC page (ADR 0012). A checked RBC row with no stated deadline is listed for 21 days after its check. Scotiabank rows come from one read of its public search page, which robots.txt allows, on 2026-12-15 | Live | Title, link, location and posted date as entered; no description |
| GDELT DOC 2.0 API | News (v2) | Public API | Approved | Headline, outlet, date, URL, query, matched terms only |
| BetaKit RSS | News (v2) | Site RSS feed | Approved | Same as GDELT |
| Canada.ca news feeds | News (v2) | Open Government Licence | Approved | Same as GDELT |
| Newswire.ca, GlobeNewswire | News (v2) | RSS | Candidate: terms check + ADR | — |
| University newsroom RSS | News (v2) | RSS | Candidate: terms check + ADR | — |
| Google News RSS | News (v2) | RSS search | Candidate: automated use not clearly permitted; check before v2 | — |
| Statistics Canada Web Data Service | Market context (v3) | Open API | Approved; table ID to confirm | Aggregate counts |

**Never sources** (ADR 0004): LinkedIn, Indeed, Glassdoor, Reddit. They may appear only as outbound links.

**Out of scope** (ADR 0003): Workday career sites. ADR 0012 approved five employers, but fetching them is stopped.

**Politeness:** every request sends `User-Agent: co-op-radar-canada/0.1 (student project; +https://github.com/suryalionael/co-op-radar-canada)` and waits at least 1 second between requests to the same host (2 seconds for program pages). A program page whose connection drops or times out is fetched once more after 15 seconds; an HTTP error status is not retried, and no request tries to pass a bot challenge.
