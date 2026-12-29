# 0012: Workday, employer by employer

- **Status:** Accepted 2026-12-07; fetching stopped 2026-12-23 (see [Outcome](#outcome-stopped-december-23-2026))
- **Date:** 2026-12-07
- **Deciders:** Lionael Surya
- **Amends:** [0003](0003-workday-out-of-scope.md), which stays in force for every employer not approved here

## Context

ADR 0003 kept Workday out and said to revisit it "employer by employer, with the employer's terms checked first". Workday held 37% of the curated reference list's listings on October 30, 2026 (ADR 0009).

On December 7, 2026, a browser session checked 15 employers. For each one it read the careers landing page (link targets only, without clicking), the employer's website Terms of Use, and the Workday tenant's `robots.txt`. It opened no job search results, no postings and no `/wday/cxs/` URL.

### What the checks found

| Employer | System | Workday host / site | Employer terms on automated access | robots.txt |
|---|---|---|---|---|
| CIBC | Workday | cibc.wd3.myworkdayjobs.com `/search`, `/campus` | none found | Allows both sites |
| Manulife | Workday (Phenom front end) | manulife.wd3.myworkdayjobs.com `/MFCJH_Jobs` | none found | Allows `/MFCJH_Jobs/` |
| OTPP | Workday | otppb.wd3.myworkdayjobs.com `/OntarioTeachers_Careers` | none found | Allows the site |
| PSP Investments | Workday | investpsp.wd3.myworkdayjobs.com `/psp_careers` | none found | Allows the site |
| TMX Group | Workday | tmx.wd3.myworkdayjobs.com `/TMX_Careers` | none found | Allows the site |
| Desjardins | Workday | desjardins.wd10.myworkdayjobs.com `/Desjardins`, `/EtudiantsetStagiaires` | none found (general terms only) | Allows both sites |
| TD | Workday | td.wd3.myworkdayjobs.com `/TD_Bank_Careers` | **Forbids** robots, spiders and scrapers | Allows the site |
| Sun Life | Workday | sunlife.wd3.myworkdayjobs.com `/Campus` and others | **Forbids** scraping and data-mining | Allows the sites |
| RBC | Phenom; Apply host not confirmed | — | **Forbids** spiders and screen scraping | — |
| Canada Life | SAP SuccessFactors | — | **Forbids** scraping | — |
| BMO, OMERS, Intact | Phenom / Paradox; Apply host not confirmed | — | none found | — |
| Scotiabank | SAP SuccessFactors | — | none found | — |
| National Bank | Avature | — | none found | — |

### The terms that forbid it, verbatim

- **RBC** (rbc.com/legal): "You may not gather, extract, reproduce and/or display on any other non-RBC website or other online service, any material on or from the Websites, whether or not by the use of spiders or other 'screen scraping' software or system used to extract data without the express consent of Royal Bank."
- **TD** (td.com legal notices and disclaimers): "You may not access, monitor or copy any content on the Website or any TD Bank Group server using any robot, deep-link, spider, scraper or other automated means or any manual process."
- **Sun Life** (sunlife.com legal): "You may not frame, mirror, scrape or data-mine the Services or any of the Content in any form and by any method without the written permission of Sunlife."
- **Canada Life** (canadalife.com/terms-of-use.html): "Accessing or searching our Online Services by any means other than our publicly supported interfaces (for example, "scraping")."

Terms read with no clause found: CIBC, Manulife, OTPP, PSP Investments, TMX Group, Desjardins (general terms), BMO, Scotiabank, Intact, OMERS, National Bank.

### What each robots.txt has in common

All eight Workday `robots.txt` files:

- allow the public site paths;
- disallow `/refreshFacet/`;
- publish a `siteMap.xml` per site;
- say nothing about `/wday/cxs/`.

### Workday's own terms

Workday's Website Terms (workday.com/en-us/legal/site-terms.html, last updated 08/13/2026) forbid scraping and ignoring `robots.txt` on its "Sites". Those Sites are workday.com plus "any web pages … that directly reference these Terms". Whether myworkdayjobs.com career pages reference these Terms has **not** been checked.

## Decision

**First proposed:** CIBC, Manulife, OTPP, PSP Investments, TMX Group and Desjardins (see the final list below). Their employer terms are silent on automated access, and their `robots.txt` allows the career site.

**Excluded:** TD, Sun Life, RBC and Canada Life, because their terms forbid automated access. Even where a clause may not strictly cover the Workday host, we don't argue about it: we stay on program watch and link out.

**Not Workday or not confirmed:** BMO, OMERS, Intact, Scotiabank and National Bank stay on program watch.

### How the fetcher reads

It reads the way a search engine does, and never through the undocumented JSON endpoint:

1. Read the site's published `siteMap.xml`, the list the employer gives crawlers.
2. Fetch each new job URL under the allowed site path, and read its `JobPosting` structured data, if present.
3. Never fetch `/wday/cxs/`, `/refreshFacet/`, or any site the `robots.txt` doesn't allow.
4. At most once an hour per employer, with a one-second pause between requests. Use the project's honest User-Agent, and no proxies or disguises.
5. Stop for an employer on any 403 or 429, or on any request from the employer, and flag it for review.
6. Label each posting with its source, and send applicants to the employer's own page.

### Follow-up checks (December 7, 2026)

1. **Workday's terms don't reach the career pages.** The footer of cibc.wd3.myworkdayjobs.com/campus holds only social links and "© 2026 Workday, Inc. All rights reserved." It has no Terms, Legal or Privacy link anywhere on the page. Workday's Website Terms cover pages "that directly reference these Terms", and this page doesn't reference them. Only CIBC was checked: each employer's footer is rechecked when it is added.
2. **The sitemap route works.** `/campus/siteMap.xml` listed 14 job URLs. The raw HTML of the first one, fetched without running scripts and so without any `/wday/cxs/` call, holds one `JobPosting` JSON-LD block with: title, `datePosted`, `validThrough`, location, `hiringOrganization`, an identifier and the full description. It has no salary or apply URL; the page URL is the apply link. Strings contain HTML entities (`&nbsp;`) that need decoding.
3. **Desjardins forbids reproduction.** No careers-specific terms exist. Its general terms (desjardins.com/en/terms-use-legal-notes/jurisdiction.html) say: "It is prohibited to reproduce by any means whatsoever the information, data, text, software, music, sounds, photos, images, videos, communications and other materials (collectively "Content") included with the Service." Desjardins moves to **excluded**, pending written permission.

### Final list

**Approved:** CIBC, Manulife, OTPP, PSP Investments and TMX Group.

**Excluded:** TD, Sun Life, RBC, Canada Life and Desjardins.

### What we publish for Workday postings

We publish less for Workday postings than for Greenhouse, Lever and Ashby. Their terms are silent rather than permissive, so:

- We publish the extracted facts (term, duration, province, pay, dates) and the short evidence sentence behind each one, with a link to the employer's page.
- We do not publish the full description (ADR 0010's description pages). It is stored raw on the `data` branch for re-extraction only.

## Implementation

`pipeline/sources/workday.py`. Board tokens in the company sheet:

| Employer | board_token |
|---|---|
| CIBC | `cibc.wd3.campus+search` |
| Manulife | `manulife.wd3.MFCJH_Jobs` |
| OTPP | `otppb.wd3.OntarioTeachers_Careers` |
| PSP Investments | `investpsp.wd3.psp_careers` |
| TMX Group | `tmx.wd3.TMX_Careers` |

- The host is always built as `<tenant>.<pod>.myworkdayjobs.com`, and the tenant must be in `APPROVED_TENANTS`, so a sheet edit can't add an employer that hasn't been checked.
- The fetcher runs in the existing daily job, not hourly. Only job URLs whose title (read from the URL) looks like a student role or names a season are fetched, up to 150 per board per day.
- `validThrough` is kept in the raw record but not shown as a deadline. In the one page checked it was seven days after `datePosted`, which looks like a site default rather than a real closing date.

## Consequences

- Adds five large Canadian employers, among them CIBC (one of the big five banks), without touching any employer whose terms object.
- TD, RBC, Sun Life and Desjardins stay out of automatic postings. The About page has to say so by name.
- `robots.txt` and the terms are rechecked whenever the employer list changes, and at least once per hiring season.

## Outcome: stopped (December 23, 2026)

**The sites refused us.** On the 17 days with a saved run from December 7 to 24 (UTC), CIBC, Manulife, OTPP and PSP Investments answered HTTP 429 every day, from the first run on. TMX Group answered once, on December 22, and gave two student postings. We were refused after a few requests per employer, a second or more apart.

**Likely cause, not proven:** Workday limits requests from GitHub's shared runners. All five employers refuse within seconds of each other, while the other job boards answer the same run. We store only the status code, not the response, so the logs can't confirm it.

**Decision:** Rule 5 above says to stop on a 429 and review. After review, we stop fetching all five. We don't move the job to another server or use a proxy, because that would be working around a refusal.

What changes:

- `workday` is in `STOPPED_SOURCES` (`pipeline/models.py`). The daily run skips those boards and doesn't count them as read.
- The boards stay in the company sheet, so each company page still links to the employer's own job board.
- Postings already collected from Workday are marked closed, since no later fetch could close them.
- CIBC, OTPP, PSP Investments and TMX Group stay on program watch. Manulife has no page we can read (its careers site returns 403), so students only get the link.
- The About page says these five are not read.

**To start again:** get permission or an approved access route from an employer or Workday, record it here, then remove `workday` from `STOPPED_SOURCES`.
