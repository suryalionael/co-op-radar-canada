import { ArrowUpRight } from "./Icons";
import { daysBetween, formatAge, formatDay } from "@/lib/format";
import type { AdzunaListing } from "@/lib/types";

/**
 * Listings from Adzuna's job search (ADR 0015), under the board and apart from it. Adzuna's terms ask
 * for an "Adzuna" label of at least 116 × 23 px on each listing, linked to Adzuna, and allow no figures
 * derived from the listings, so this section shows no count.
 */
export function AdzunaList({ listings, dataDate }: { listings: AdzunaListing[]; dataDate: string | null }) {
  if (listings.length === 0) return null;
  return (
    <section aria-labelledby="adzuna-heading" className="mt-12">
      <h2 id="adzuna-heading" className="text-xl font-black">
        More listings from Adzuna
      </h2>
      <p className="mt-1 max-w-[70ch] text-sm text-muted">
        Found through Adzuna&rsquo;s job search, from employers whose boards we don&rsquo;t read. We haven&rsquo;t
        checked their term or length, and they aren&rsquo;t in any of our counts. Each link opens the listing on
        Adzuna.
      </p>
      <ul className="mt-4 border-t border-border">
        {listings.map((l) => {
          const age = l.posted && dataDate ? Math.max(0, daysBetween(l.posted, dataDate)) : null;
          return (
            <li key={l.id} className="relative border-b border-border bg-surface transition-colors hover:bg-bg">
              <article
                aria-labelledby={`a-${l.id}`}
                className="grid grid-cols-[3.25rem_minmax(0,1fr)] gap-x-4 gap-y-2 px-4 py-3 md:grid-cols-[4.5rem_minmax(0,1fr)_auto] md:items-center md:px-5 md:py-2.5"
              >
                <p className="row-span-2 text-right md:row-span-1">
                  <span className="sr-only">Posted </span>
                  <span className="figures block text-xl font-black leading-none">
                    {age === null ? "—" : formatAge(age)}
                  </span>
                  {l.posted && <span className="figures mt-1 block text-xs text-muted">{formatDay(l.posted)}</span>}
                </p>
                <div className="min-w-0">
                  <h3 id={`a-${l.id}`} className="font-sans text-base font-bold leading-snug break-words">
                    <a
                      href={l.url}
                      target="_blank"
                      rel="noopener noreferrer nofollow"
                      className="after:absolute after:inset-0 after:content-[''] hover:text-link hover:underline"
                    >
                      {l.title}
                      <span className="sr-only"> at {l.company} (opens on Adzuna)</span>
                    </a>
                  </h3>
                  <p className="truncate text-sm text-muted">
                    {l.company}
                    {l.location ? ` · ${l.location}` : ""}
                  </p>
                </div>
                <div className="relative z-10 flex items-center gap-3">
                  <a
                    href="https://www.adzuna.ca/"
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex h-7 min-w-[7.25rem] items-center justify-center border-[1.5px] border-fg px-3 font-display text-[0.8125rem] font-bold hover:bg-fg hover:text-bg transition-colors"
                  >
                    via Adzuna
                  </a>
                  <a
                    href={l.url}
                    target="_blank"
                    rel="noopener noreferrer nofollow"
                    aria-hidden="true"
                    tabIndex={-1}
                    className="inline-flex min-h-11 items-center font-display font-extrabold text-link underline decoration-2 underline-offset-4 hover:decoration-[3px]"
                  >
                    View&nbsp;
                    <ArrowUpRight />
                  </a>
                </div>
              </article>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
