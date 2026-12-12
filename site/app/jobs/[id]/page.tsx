import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { EvidenceQuote } from "@/components/EvidenceQuote";
import { ArrowLeft, ArrowUpRight } from "@/components/Icons";
import { SaveButton } from "@/components/SaveButton";
import { getCompany, getDescription, getPosting, getPostings } from "@/lib/data";
import { durationNote, formatDay, formatPay, formatPlate, REMOTE_LABELS, SOURCES, WORK_AUTH_LABELS } from "@/lib/format";
import type { Posting } from "@/lib/types";

export const dynamicParams = false;

export function generateStaticParams() {
  return getPostings().map((p) => ({ id: p.id }));
}

export async function generateMetadata({ params }: { params: Promise<{ id: string }> }): Promise<Metadata> {
  const p = getPosting((await params).id);
  return p
    ? { title: `${p.title} · ${p.employer}`, description: `${p.title} at ${p.employer}. ${p.location_raw}.` }
    : {};
}

function ApplyButton({ p, where }: { p: Posting; where: "top" | "bottom" }) {
  if (!/^https?:\/\//i.test(p.url)) return null;
  return (
    <a
      href={p.url}
      target="_blank"
      rel="noopener noreferrer"
      data-apply={where}
      className="inline-flex min-h-12 items-center gap-2 bg-go px-7 font-display text-lg font-extrabold text-go-fg transition-colors hover:bg-fg hover:text-bg"
    >
      Apply on {p.employer}&rsquo;s site
      <ArrowUpRight />
      <span className="sr-only"> (opens in a new tab)</span>
    </a>
  );
}

export default async function JobPage({ params }: { params: Promise<{ id: string }> }) {
  const p = getPosting((await params).id);
  if (!p) notFound();
  // Sanitised by pipeline/sanitize.py when it was written; see site/lib/data.ts.
  const description = getDescription(p.id);
  const company = getCompany(p.employer_id);
  const remote = REMOTE_LABELS[p.remote];
  const ambiguous = !p.terms.length && p.term_status === "ambiguous" ? p.evidence.term_ambiguous : undefined;
  const hasLength = p.duration_options_months.length > 0;
  const termContext = p.evidence.term_context;
  const showTermQuote = termContext && termContext !== p.title;
  const durationSpan = p.evidence.duration?.split(" | ")[0];
  const durationContext = p.duration_status === "stated" ? p.evidence.duration_context : undefined;
  const datesContext =
    p.duration_status === "inferred_from_dates" && p.evidence.term_dates && !termContext?.includes(p.evidence.term_dates)
      ? p.evidence.term_dates
      : undefined;
  const chip = "border-[1.5px] border-border bg-surface px-2.5 py-1 text-sm font-bold";
  const pay = formatPay(p);
  const restricted = p.work_auth === "citizen_pr" || p.work_auth === "clearance";
  const quote = (text?: string) => (text && text.length > 320 ? `${text.slice(0, 317).trimEnd()}…` : text);

  return (
    <article className="mx-auto max-w-[46rem]">
      <p>
        <Link href="/" className="inline-flex min-h-11 items-center font-bold text-link underline">
          <ArrowLeft />
          &nbsp;All jobs
        </Link>
      </p>

      <header className="mt-2 flex items-start gap-4">
        <div
          aria-hidden="true"
          className="grid size-14 shrink-0 place-items-center bg-ink-bar font-display text-2xl font-black text-ink-bar-fg"
        >
          {p.employer.charAt(0).toUpperCase()}
        </div>
        <div className="min-w-0">
          <h1 className="break-words text-[clamp(1.75rem,1.2rem+2vw,2.5rem)] font-black tracking-[-0.02em]">{p.title}</h1>
          <p className="mt-1 text-lg">
            <Link href={`/companies/${p.employer_id}/`} className="font-bold underline decoration-dotted underline-offset-4 hover:text-link">
              {p.employer}
            </Link>
            <span className="text-muted"> is hiring</span>
          </p>
        </div>
      </header>

      <ul className="mt-5 flex flex-wrap gap-2" aria-label="At a glance">
        <li className={chip}>{p.location_raw || "Location not stated"}</li>
        {remote && <li className={chip}>{remote}</li>}
        {p.terms.length > 0 && <li className={chip}>{p.terms.join(" / ")}</li>}
        <li
          className={`plate-type px-2.5 py-1 text-sm ${
            !hasLength
              ? "border-[1.5px] border-dashed border-border text-muted"
              : p.duration_status === "stated"
                ? "bg-go text-go-fg"
                : "border-[1.5px] border-go text-go"
          }`}
        >
          {hasLength ? formatPlate(p.duration_options_months, p.duration_is_range) : "length not stated"}
        </li>
        {pay && <li className={`${chip} figures`}>{pay}</li>}
        {restricted && p.work_auth && (
          <li className="border-[1.5px] border-warning bg-surface px-2.5 py-1 text-sm font-bold text-warning">
            {WORK_AUTH_LABELS[p.work_auth]}
          </li>
        )}
      </ul>

      <div className="mt-6 flex flex-wrap gap-3">
        <ApplyButton p={p} where="top" />
        <SaveButton posting={p} size="page" />
      </div>

      <section aria-labelledby="facts" className="mt-8 border-[1.5px] border-fg bg-surface p-5">
        <h2 id="facts" className="text-lg font-black">
          What the posting says
        </h2>
        <p className="mt-1 text-sm text-muted">
          We read these from the posting itself. If it doesn&rsquo;t say, we don&rsquo;t guess.
        </p>
        <dl className="mt-4 space-y-4">
          <div>
            <dt className="plate-type text-xs text-muted">Term</dt>
            <dd className="mt-1 font-bold">
              {p.terms.length ? p.terms.join(" / ") : <span className="font-normal italic text-muted">{ambiguous ? "unclear" : "not stated"}</span>}
            </dd>
            {showTermQuote && <EvidenceQuote context={termContext} span={p.evidence.term} />}
            {ambiguous && (
              <p className="mt-1 text-sm text-warning">
                The posting says &ldquo;{ambiguous.split(" | ")[0]}&rdquo;, which means different months at different
                schools (May to August at Waterloo, January to April at SFU). Check the dates with the employer.
              </p>
            )}
            {p.term_status === "inferred" && (
              <p className="mt-1 text-sm text-muted">
                The posting names the season but not the year; we assume the next one. Check with the employer.
              </p>
            )}
            {p.flag_term_in_past && (
              <p className="mt-1 text-sm text-warning">
                This term has already started or ended. Check the dates with the employer.
              </p>
            )}
          </div>
          <div>
            <dt className="plate-type text-xs text-muted">Length</dt>
            <dd className="mt-1 font-bold">
              {hasLength ? (
                <>
                  {formatPlate(p.duration_options_months, p.duration_is_range)}{" "}
                  <span className="text-sm font-normal text-muted">· {durationNote(p)}</span>
                </>
              ) : (
                <span className="font-normal italic text-muted">not stated</span>
              )}
            </dd>
            {durationContext && <EvidenceQuote context={durationContext} span={durationSpan} />}
            {datesContext && <EvidenceQuote context={datesContext} span={datesContext} />}
          </div>
          <div>
            <dt className="plate-type text-xs text-muted">Pay</dt>
            <dd className="mt-1 font-bold">
              {pay ? (
                <>
                  <span className="figures">{pay}</span>
                  {p.pay_currency === "CAD" && <span className="text-sm font-normal text-muted"> · Canadian dollars</span>}
                </>
              ) : (
                <span className="font-normal italic text-muted">not stated</span>
              )}
            </dd>
            {pay && p.evidence.pay_context && <EvidenceQuote context={p.evidence.pay_context} span={p.evidence.pay} />}
          </div>
          <div>
            <dt className="plate-type text-xs text-muted">Who can apply</dt>
            <dd className={`mt-1 font-bold ${restricted ? "text-warning" : ""}`}>
              {p.work_auth ? WORK_AUTH_LABELS[p.work_auth] : <span className="font-normal italic text-muted">no restriction stated</span>}
            </dd>
            {p.work_auth && p.evidence.work_auth && <EvidenceQuote context={quote(p.evidence.work_auth)!} />}
            {p.work_auth === "no_sponsorship" && (
              <p className="mt-1 max-w-[58ch] text-sm text-muted">
                Co-op students usually work on a co-op work permit, which doesn&rsquo;t need employer sponsorship.
                Check with your co-op office.
              </p>
            )}
          </div>
          {(p.existing_vacancy != null || p.ai_screening != null) && (
            <div>
              <dt className="plate-type text-xs text-muted">Hiring disclosures</dt>
              <dd className="mt-1 space-y-1 font-bold">
                {p.existing_vacancy != null && (
                  <p>{p.existing_vacancy ? "For a job that exists now" : "Not for a job that exists now"}</p>
                )}
                {p.ai_screening != null && (
                  <p>{p.ai_screening ? "AI may screen applications" : "AI isn’t used to screen applications"}</p>
                )}
              </dd>
              {p.evidence.vacancy && <EvidenceQuote context={quote(p.evidence.vacancy)!} />}
              {p.evidence.ai_screening && <EvidenceQuote context={quote(p.evidence.ai_screening)!} />}
            </div>
          )}
        </dl>
      </section>

      <section aria-labelledby="about-role" className="mt-10">
        <h2 id="about-role" className="sr-only">
          About the role
        </h2>
        {description ? (
          <div className="posting-prose" dangerouslySetInnerHTML={{ __html: description }} />
        ) : (
          <p className="border-2 border-dashed border-border px-5 py-6 text-muted">
            The full text isn&rsquo;t available here. Read it on the employer&rsquo;s site.
          </p>
        )}
      </section>

      <div className="mt-10">
        <ApplyButton p={p} where="bottom" />
      </div>

      {(p.reposts || company?.typical_open) && (
        <section aria-labelledby="history" className="mt-8 border-t border-border pt-4">
          <h2 id="history" className="text-lg font-black">
            Posting history
          </h2>
          <ul className="mt-2 max-w-[58ch] list-disc space-y-1 pl-5 text-sm">
            {p.reposts && (
              <li>
                {p.employer} has posted this role{" "}
                <strong className="figures">
                  {p.reposts.count} {p.reposts.count === 1 ? "time" : "times"}
                </strong>{" "}
                before, first on{" "}
                <span className="figures">
                  {formatDay(p.reposts.since)}, {p.reposts.since.slice(0, 4)}
                </span>
                .
              </li>
            )}
            {company?.typical_open && (
              <li>
                Their student postings usually stay up for about{" "}
                <strong className="figures">{company.typical_open.days} days</strong>.
              </li>
            )}
          </ul>
        </section>
      )}

      <p className="mt-8 max-w-[52ch] border-t border-border pt-4 text-sm text-muted">
        Posting text from {p.employer}&rsquo;s {SOURCES[p.source] ?? p.source} job board, first seen {formatDay(p.first_seen)}.
        Always confirm details on the employer&rsquo;s site.
      </p>
    </article>
  );
}
