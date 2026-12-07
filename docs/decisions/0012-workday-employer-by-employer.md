# 0012: Workday, employer by employer

- **Status:** Proposed (not accepted; no fetcher code until it is)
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

## Decision (proposed)

**Approved, if the open checks below pass:** CIBC, Manulife, OTPP, PSP Investments, TMX Group and Desjardins. Their employer terms are silent on automated access, and their `robots.txt` allows the career site.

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

### Open checks before acceptance

1. Do myworkdayjobs.com career pages link to or reference Workday's Website Terms, or to other terms? Read the footer of one approved site's landing page.
2. Does a job URL from the sitemap carry `JobPosting` structured data? Check one, using its page source.
3. Check Desjardins's career-specific terms, beyond the general terms page.

## Consequences

- Adds six large Canadian employers, among them CIBC (one of the big five banks) and Desjardins, without touching any employer whose terms object.
- TD, RBC and Sun Life stay out of automatic postings. The About page has to say so by name.
- `robots.txt` and the terms are rechecked whenever the employer list changes, and at least once per hiring season.
