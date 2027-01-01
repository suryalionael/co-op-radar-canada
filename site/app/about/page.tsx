import type { Metadata } from "next";
import { alertsEnabled } from "@/lib/alerts";
import { getMeta } from "@/lib/data";

export const metadata: Metadata = {
  title: "About",
  description: "How Co-op Radar Canada collects and checks postings, and what it does not cover.",
};

const REPO = "https://github.com/suryalionael/co-op-radar-canada";

export default function AboutPage() {
  const c = getMeta().counts;
  return (
    <article className="max-w-2xl space-y-8 text-lg">
      <header>
        <h1 className="text-3xl font-semibold">About</h1>
        <p className="mt-3 text-muted">
          Co-op Radar Canada is a free tracker for Canadian co-op and internship postings, built by students for
          students.
        </p>
      </header>

      <section>
        <h2 className="text-2xl font-semibold">Why it exists</h2>
        <p className="mt-2">
          Schools approve only specific work terms, so a co-op student needs to know two things about every posting:
          which term it is for, and how long it lasts. Most postings bury this in the description, and most
          internship trackers don&rsquo;t record it at all.
        </p>
      </section>

      <section>
        <h2 className="text-2xl font-semibold">How it works</h2>
        <ol className="mt-2 list-decimal space-y-2 pl-6">
          <li>
            Once a day, we read the public job boards (Greenhouse, Lever and Ashby) and Deloitte Canada&rsquo;s job
            feed, {c.employer_boards_tracked} employers in all, and keep postings in Canada. For Deloitte we read only
            what its site publishes for search engines, and show the facts with a link to the full posting.
          </li>
          <li>
            Simple, published rules find the term, duration and province in each posting, and keep the exact words
            they came from. You can see those words under every posting.
          </li>
          <li>
            If a posting doesn&rsquo;t state its duration, we show <strong>duration not stated</strong>. We never
            guess from what an employer usually offers.
          </li>
          <li>
            The same rules read the pay a posting states, whether it&rsquo;s open only to Canadian citizens, and
            Ontario&rsquo;s required disclosures (is the job a real vacancy, and is AI used to screen applicants).
            Each one shows the sentence it came from.
          </li>
          <li>
            Program watch checks {c.programs_watched} student-program pages daily and records the day each one
            changes.
          </li>
          <li>
            Under the board, a separate list shows listings from{" "}
            <a className="text-link underline" href="https://www.adzuna.ca/" target="_blank" rel="noopener noreferrer">
              Adzuna
            </a>
            &rsquo;s job search, through its official API, for employers whose boards we don&rsquo;t read. We
            don&rsquo;t check their term or length, and we keep them out of every count on this site, as Adzuna&rsquo;s
            terms ask.
          </li>
        </ol>
      </section>

      <section>
        <h2 className="text-2xl font-semibold">Tools for your search</h2>
        <ul className="mt-2 list-disc space-y-2 pl-6">
          <li>
            <strong>My school</strong> (under More filters) hides roles whose stated term or length doesn&rsquo;t fit
            your program&rsquo;s usual work terms. Each school&rsquo;s rules link to its own page.
          </li>
          <li>
            <strong>Saved</strong> keeps the roles you bookmark and where each application stands, in your browser
            only. No account, and nothing is sent to us.
          </li>
          <li>
            <strong>My fit</strong> compares the skills on your resume with the ones open postings name. Your resume is
            read on your device and never uploaded; only the list of skills is kept, in your browser.
          </li>
          <li>
            <strong>Calendar feeds</strong> on the Companies and Programs pages put hiring seasons and program
            openings in Google, Apple or Outlook Calendar.
          </li>
          <li>
            <strong>Season</strong> counts this year&rsquo;s postings by week, term, length, pay and province.
          </li>
          {alertsEnabled && (
            <li>
              <strong>Alerts</strong> email you new roles that match your filters, once a day at most. You confirm your
              address first, and every email has a one-click unsubscribe.
            </li>
          )}
        </ul>
      </section>

      <section className="rounded-md bg-surface p-6">
        <h2 className="text-2xl font-semibold">What it does not cover</h2>
        <p className="mt-2">
          This site does not list every co-op in Canada. Most large Canadian banks, insurers, pension funds and
          governments post jobs on systems with no public posting API, such as Workday, so their postings{" "}
          <strong>do not appear here automatically</strong>. RBC, TD, Sun Life and Desjardins have terms that rule it
          out. CIBC, Manulife, Ontario Teachers&rsquo;, PSP Investments and TMX Group don&rsquo;t, but their Workday
          sites turned our daily check away, so we stopped asking in December 2026. Where we can read an
          employer&rsquo;s student page, Program watch follows it instead.
        </p>
        <p className="mt-2">
          How big the gap is: in a hand-curated list of Canadian tech internships checked on October 30, 2026, about a
          quarter of the open listings (70 of 295) and a third of the companies (34 of 107) were on the job boards we
          read. Workday alone held 37% of the listings.{" "}
          <a
            className="text-accent underline"
            href={`${REPO}/blob/main/docs/decisions/0009-reference-list-platform-coverage.md`}
          >
            How we measured this
          </a>
          . Which employers we read, and why:{" "}
          <a className="text-accent underline" href={`${REPO}/blob/main/docs/decisions/0012-workday-employer-by-employer.md`}>
            the Workday decision
          </a>
          .
        </p>
        <p className="mt-2">
          We never collect anything from LinkedIn, Indeed, Glassdoor or Reddit; their terms don&rsquo;t allow it.
        </p>
      </section>

      <section>
        <h2 className="text-2xl font-semibold">How accurate is it?</h2>
        <p className="mt-2">
          We check the extraction rules against 200 labelled postings and publish the results, with counts and
          confidence intervals, in the{" "}
          <a className="text-accent underline" href={`${REPO}/blob/main/docs/evaluation.md`}>
            evaluation report
          </a>
          . A wrong duration is treated as worse than &ldquo;not stated&rdquo;. Those labels were made by an AI model,
          so the figures are provisional until a person&rsquo;s independent labels of the same postings are compared
          with them.
        </p>
      </section>

      <section>
        <h2 className="text-2xl font-semibold">Who made it</h2>
        <p className="mt-2">
          Lionael Surya (Lio) and Ei Htoo, Seneca Polytechnic, Toronto. The code, rules and data are open on{" "}
          <a className="text-accent underline" href={REPO}>
            GitHub
          </a>
          . Suggestions for employers or program pages to track are welcome as{" "}
          <a className="text-accent underline" href={`${REPO}/issues`}>
            issues
          </a>
          .
        </p>
      </section>

      <section className="max-w-[56ch] text-base text-muted">
        <h2 className="text-xl font-semibold text-fg">Disclaimer</h2>
        <p className="mt-2">
          Co-op Radar Canada is an independent student project. It is not affiliated with, endorsed by, or sponsored
          by any employer, job board, school or government listed on the site. Always confirm details on the original
          posting before applying. Visits are counted with Vercel Web Analytics, which uses no cookies.
        </p>
      </section>
    </article>
  );
}
