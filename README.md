# Co-op Radar Canada

Free tracker for Canadian co-op and internship postings, with verified term, duration and province, plus alerts when student programs open. Public sources only, $0 to run.

**Live site: [co-op-radar-canada.vercel.app](https://co-op-radar-canada.vercel.app)**

**Company list: [Co-op Radar companies (Google Sheet)](https://docs.google.com/spreadsheets/d/1RFY_fErRSApQla3tFlW2cdJhslf83lfDwe_4iV7EdKc/edit)**. Anyone can view it; the team edits it, and the daily run copies it into `config/companies.csv`. How to edit it: [`docs/deploy.md`](docs/deploy.md#the-company-sheet).

> **Status: building v1 (launch target Dec 13, 2026).** The site is live and updated daily, ahead of the public launch. Phase 0 is done: on 2026-10-30, 171 employer job boards had **177 Canadian student postings** under the counting rules in [ADR 0001](docs/decisions/0001-coverage-thresholds.md), so v1 goes ahead as planned. The daily pipeline is running. Extractor precision and recall are measured on 200 postings labelled by Claude (an AI model), not yet checked against human labels; see the Evaluation section. No metric is reported until it has been measured.

---

## Why this exists

Canadian co-op students search differently from most internship seekers. Schools approve only specific work terms, so a student needs to know two things about every posting: **which term** it is (for example, Summer 2027) and **how long** it lasts (4, 8, 12 or 16 months). Most postings bury this in the description, and most internship trackers are US-focused and don't record it at all.

Many large Canadian employers and public-sector programs also announce *when* their student hiring opens weeks before the postings appear. Nobody collects those dates in one place.

Co-op Radar Canada aims to answer three questions:

1. **What is open right now?** Student postings with the term, duration and province extracted and checked, so you can filter to "Summer 2027, 4 months, Ontario" in one click.
2. **When do the big student programs open?** Daily monitoring of student-program pages, flagging the day each one changes.
3. **What student opportunities are in the news?** Headlines about co-op, internship and summer-job programs, new programs, and government funding for student hires. News is a hint, not an opening, and the site labels it that way.

## Principles

- **$0 to run.** GitHub Actions for scheduling, a static site for hosting. No paid APIs, no database server.
- **Public, permitted sources only.** Official job-board APIs, RSS feeds and open-data APIs. No scraping of LinkedIn, Indeed, Glassdoor or Reddit, and no unofficial access to Workday career sites.
- **Every fact is traceable.** Each posting keeps its source URL, fetch date, and the exact text each extracted field came from.
- **Honest labels.** If a posting doesn't state its duration, the site says "duration not stated" instead of guessing.
- **Explainable over clever.** Rules and simple models first. A more complex method replaces a simpler one only if it wins on a published evaluation. No LLM runs in the production pipeline.

## How it will work

A scheduled job runs once a day:

1. **Postings.** For each company with a job board in `config/companies.csv` (a copy of the team's [company sheet](https://docs.google.com/spreadsheets/d/1RFY_fErRSApQla3tFlW2cdJhslf83lfDwe_4iV7EdKc/edit)), fetch open jobs from that employer's public Greenhouse, Lever or Ashby job-board API. Keep Canadian and remote postings and save a dated snapshot.
2. **Extraction.** Rule-based extractors find the term, duration, province and role track in each posting, storing the matching text span as evidence.
3. **Program watch.** Fetch about 50 student-program pages, fingerprint their main text, and record the date whenever it changes.
4. **News (v2).** Search public news APIs and RSS feeds for student-opportunity headlines. Store only the headline, outlet, date and link, never article text.
5. **Build.** DuckDB combines everything into small JSON files, and a static Next.js site lets visitors search and filter in their own browser.

### Azure add-on

On top of the free pipeline, an optional Azure layer ([ADR 0011](docs/decisions/0011-azure-warehouse-api-alerts.md), setup in [`docs/azure.md`](docs/azure.md)) loads every posting into an Azure SQL warehouse each day, serves a read-only API (`/api/postings`, `/api/companies`, `/api/stats`) from Azure Functions, and sends email alerts with double opt-in. The site never depends on it.

## What it does not cover

Most large Canadian banks, insurers and pension funds post jobs on Workday, which has no public posting API. Their postings will not appear automatically. The site covers these employers through program watch and links to their own career pages instead, and says so on its About page.

How big the gap is: in a curated list of Canadian tech internships, about a quarter of the open 2027 listings (70 of 295) and a third of the companies (34 of 107) were on Greenhouse, Lever or Ashby, the platforms this project reads. Workday alone held 37% of the listings; iCIMS, Oracle, Eightfold and employers' own career sites most of the rest. Details and caveats are in [ADR 0009](docs/decisions/0009-reference-list-platform-coverage.md).

## Evaluation

Measured on 2026-11-23 against 200 labelled postings, reported with counts and 95% Wilson intervals. A wrong duration is treated as worse than "not stated", so the target is duration precision of at least 0.95.

**Provisional:** the 200 labels were written by Claude (an AI model), which also wrote the extraction rules, so they are not independent of them. A second, human labeller's 40 rows will measure agreement before these figures are treated as final.

| Field | Labelled examples | Precision | Recall |
|---|---|---|---|
| Term | 102 | 102/102 = 1.00 (95% CI 0.96–1.00) | 102/102 = 1.00 (95% CI 0.96–1.00) |
| Duration | 79 | 72/72 = 1.00 (95% CI 0.95–1.00) | 72/79 = 0.91 (95% CI 0.83–0.96) |
| Province | 196 | 195/198 = 0.98 (95% CI 0.96–0.99) | 195/196 = 0.99 (95% CI 0.97–1.00) |
| Track | 200 | 142/200 = 0.71 (95% CI 0.64–0.77) | 142/200 = 0.71 (95% CI 0.64–0.77) |

Every error, the labelling rules and the comparison with a naive baseline are in [`docs/evaluation.md`](docs/evaluation.md).

## Roadmap

| Phase | Target | Scope |
|---|---|---|
| Phase 0 | Done Oct 30, 2026 | Coverage check: 177 Canadian student postings on 171 boards; decision in ADR 0001: build v1 |
| v1 | Dec 2026 | Daily postings pipeline, evaluated extractors, program watch, public static site |
| v2 | Jan 2027 | Posting submissions, employer pages, student-opportunity news, weekly digest and RSS |
| v3 | Spring 2027 | Market view, recruiting calendar, season write-up |

The week-by-week schedule, with what is done and what is next, is in [`docs/timeline.md`](docs/timeline.md).

## Ideas list

Lio's running list of ideas, kept here for reference. "Building" means work has started; everything else is open.

| Idea | Status | Notes |
|---|---|---|
| Jobs-first board, like Speedrun's internship page | Live | Search, filter shortcuts, dense rows. Design: `docs/superpowers/specs/2026-11-23-board-redesign-design.md` |
| Companies section | Live | Every tracked company, with open roles and status, edited in a Google Sheet. Expand with the negarprh list once the owner's permission is in writing |
| Hiring window per company | Live | Researched months from the sheet, or the months postings usually appear (needs history to be reliable) |
| Job detail pages | Live | Full description, verified term and length, and an Apply button to the employer |
| Program watch | Live | Daily checks of big employers' student pages (banks, governments) |
| Recruiting calendar | Live (feeds) | Calendar feeds of company hiring seasons and program openings; fills in as hiring months are researched |
| Weekly digest, RSS and alerts | Live (alerts, RSS) | Email alerts through Azure; `/feed.xml` lists the 50 newest postings |
| Student-opportunity news | Planned (v2) | Metadata and links only, labelled as hints |
| Posting submissions | Live | Issue form; an Action checks each one (own-site link, not a duplicate, deadline, required fields) and labels it for review |
| Employer pages | Planned (v2) | Partly covered by the company pages |
| LinkedIn link-outs | Live | Outbound LinkedIn and Indeed search links on the board; nothing is fetched from either |
| Indonesian internships | Open question | A separate board, or out of scope? |
| Cheaper AI help | Idea | Route simple Claude Code tasks to smaller models (subagents) |
| Market view and season write-up | Live (Season page) | Weekly postings, terms, lengths, pay by field, who can apply; the write-up comes at season end |
| Pay, citizenship and disclosures | Live | Stated pay (Ontario and B.C. pay-transparency laws), citizens-only and clearance roles, Ontario vacancy and AI-screening disclosures, each with the posting's words |
| Fits my school | Live | Work-term rules for 8 programs, cited; add more schools in `site/lib/schools.ts` |
| Saved jobs and application tracker | Live | In the browser only, with CSV export |
| Posting history | Live | Reposts and how long a company's postings usually stay up; fills in as history builds |
| AI help for missed facts (Azure OpenAI) | Idea | Only for postings the rules miss, keeping only answers quoted word for word; needs a spending cap |

## Repository layout

```
config/            employer list, program pages, news queries
scripts/           one-off scripts, such as the Phase 0 coverage check
pipeline/          fetching, extraction, news processing, site data build
data/              processed outputs and hand-labelled sets
tests/             pytest suite
site/              Next.js static site
docs/brief.md      full project brief
docs/decisions/    architecture decision records (one per decision)
docs/timeline.md   phase-by-phase schedule
docs/kanban.md     task board
```

## Running locally

Requires Python 3.12.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest
```

Phase 0:

```bash
python scripts/coverage_spike.py         # fetch every seed board once, save to data/coverage/
```

`scripts/check_board_tokens.py` checks which platform a candidate board token lives on, for adding companies to the company sheet (`config/companies.csv`).

Pipeline (the daily Action runs the same commands; `data-branch/` is a checkout of the `data` branch):

```bash
git worktree add data-branch data        # or: git worktree add --orphan -b data data-branch
python -m pipeline.cli fetch-postings   --data-root data-branch
python -m pipeline.cli fetch-programs   --data-root data-branch
python -m pipeline.cli process-postings --data-root data-branch   # writes data/processed/postings.parquet
python -m pipeline.cli process-programs --data-root data-branch
python -m pipeline.cli label-sheet      --data-root data-branch   # rows to hand-label in data/labels/
python -m pipeline.cli evaluate         --data-root data-branch   # precision and recall with 95% intervals
python -m pipeline.cli reference-recall --data-root data-branch   # recall against a curated list (ADR 0007)
```

Program watch only fetches pages in `config/programs.yaml` whose URL has been checked by hand (`verified` set).

Site (Next.js static export, deployed on Vercel; see [`docs/deploy.md`](docs/deploy.md)):

```bash
python -m pipeline.cli build-site-data   # data/processed -> site/public/data
cd site && npm install
npm run dev:sample                        # fictional sample data, clearly bannered
npm run dev                               # real data
```

The design system is in [`DESIGN.md`](DESIGN.md).

## Design decisions

Every meaningful choice (which sources to use, how raw data is stored, why Workday is out of scope) is written up as a short decision record in [`docs/decisions/`](docs/decisions/). The full project brief is in [`docs/brief.md`](docs/brief.md).

## Team

Built by Lionael Surya (lead) and Ei Htoo. Who does what is in [`docs/team.md`](docs/team.md); open work is on the [kanban board](docs/kanban.md) and in [`TODO.md`](TODO.md).

## Contributing

See [`CONTRIBUTING.md`](CONTRIBUTING.md). A submission form for postings the pipeline can't reach is planned for v2. Until then, feel free to open an issue with suggestions for employers or student-program pages to track.

## Related projects

- [negarprh/Canadian-Tech-Internships-2027](https://github.com/negarprh/Canadian-Tech-Internships-2027), a hand-curated list of Canadian tech internships. We use it for seeding and evaluation only: its links helped find employer job boards, and it is the reference for our recall check and platform breakdown. We never republish its listings ([ADR 0007](docs/decisions/0007-curated-reference-list.md)).
- [HamzaPM58/coop-watcher](https://github.com/HamzaPM58/coop-watcher), a script that sorts Lever co-op postings. It inspired our use of each board's structured job-type field as a co-op signal, and the "Internal Audit" regression cases in our role detection. No code is copied from it ([ADR 0008](docs/decisions/0008-structured-job-type-fields.md)).

## Disclaimer

Co-op Radar Canada is an independent student project. It is not affiliated with, endorsed by, or sponsored by any employer, job board, school, or government listed on the site. Always confirm details on the original posting before applying.

## Author

Built by Lionael Surya (Lio), Honours Bachelor of Data Science & Analytics, Seneca Polytechnic, Toronto, 
with Ei Htoo Khaing (E2), Honours Bachelor of Data Science & Analytics, Seneca Polytechnic, Toronto.

## License

To be decided.
