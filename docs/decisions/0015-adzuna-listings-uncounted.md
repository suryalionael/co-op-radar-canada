# 0015: Adzuna job search API, shown but never counted

- **Status:** Accepted 2027-01-01
- **Date:** 2027-01-01
- **Deciders:** Lionael Surya
- **Related:** [0004](0004-forbidden-sites-link-outs-only.md), [0013](0013-deloitte-canada-job-feed.md)

## Context

The radar reads each employer's own job board. That leaves out every employer without a Greenhouse, Lever, Ashby or Deloitte feed. Adzuna (adzuna.ca) is a job search engine that covers Canada and offers an official API with a free key.

### What the checks found (January 1, 2027)

**Terms** (developer.adzuna.com/docs/terms_of_service), verbatim where quoted:
- Permitted use includes "Publishing Adzuna ad listings".
- "Showing our job listings on a publicly accessible job website or app, with Adzuna attribution and our links, without charging users, does not need a commercial licence."
- "You need a commercial licence if you show listings behind a login or paywall, use full job descriptions, publish figures derived from our listings (such as vacancy counts or average salaries), use our data for commercial analysis, or use it for sales prospecting or lead generation."
- Attribution: "An API user shall label each displayed advert with the phrase "Adzuna" at least 116 X 23 pixels in size, wherein the word "Adzuna" shall be hyperlinked to http://www.adzuna.co.uk or the relevant local domain".
- "Listings you show as live must be refreshed regularly, and closed jobs removed."
- On termination, remove "all insertion codes and data acquired from Adzuna from all pages of its web sites".
- "You must not contact advertisers or other content providers to obtain their listings or traffic directly".
- "The free tier is intended for evaluating the API." The limits are shown in the account, not in the terms.

**API** (developer.adzuna.com/overview and /docs/search): `https://api.adzuna.com/v1/api/jobs/{country}/search/{page}` with `app_id` and `app_key`. Each result has a title, company, location, a snippet of the description ("we currently only provide a snipped of the job description"), salary with a `salary_is_predicted` flag, a `created` date and a `redirect_url` through Adzuna.

**Website:** www.adzuna.ca/robots.txt refused us (HTTP 403). We never read the website, only the API.

## Decision

Use the Adzuna search API as a separate, uncounted source of listings.

1. Once a day, search Canada (`ca`) for intern and co-op roles in the IT and engineering categories: at most 2 categories × 2 pages of 50, so 4 calls a day, with the usual one-second pause.
2. Keep results whose title our role-type extractor reads as a student role. Drop results whose company is one we already track (it has a board feed or submission rows), so each job appears once, from the employer's own board where we have it.
3. Store only the fields we show: title, company, location, posted date, Adzuna's id and `redirect_url`. No description and no salary: the API doesn't say whether a salary is hourly or yearly, or whether Adzuna estimated it, so we leave it out rather than guess.
4. Each day's results replace the last. If a day's fetch fails, the last list stays up to 3 days old, then the section empties. Closed jobs therefore drop off within a day, or three at most.
5. The key lives in GitHub secrets (`ADZUNA_APP_ID`, `ADZUNA_APP_KEY`). Without them the step is skipped. Error messages never include the key.

### What we publish

- A separate section, "More listings from Adzuna", on the home page. Each listing links to its `redirect_url` and carries an "Adzuna" label at least 116 × 23 px linked to https://www.adzuna.ca.
- **No figure derived from Adzuna listings, anywhere:** they stay out of the headline count, company open counts, the calendar, stats, the RSS feed, the calendar feeds, the Azure SQL warehouse and the analytics site. The section itself shows no count. This holds because Adzuna data never enters the postings ledger; it lives in its own file (`site/public/data/adzuna.json`).

## Consequences

- More employers are visible, and we count none of them.
- Adzuna listings are not checked the way board postings are: there is no term, length or evidence sentence, and the section says so.
- Adzuna aggregates many sources. We don't follow its links, so we can't tell which site a listing came from. If a listing turns out to come from a site ADR 0004 forbids, that is Adzuna's licensed feed, not our fetch, but we would drop such results if we could spot them.
- If we outgrow the free tier or want Adzuna in counts, that needs a paid or commercial licence first.
- If we stop using Adzuna, we delete `adzuna.json` and the section the same day.
