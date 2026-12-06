"use client";

import Link from "next/link";
import { ArrowUpRight } from "./Icons";
import { removeJob, setStatus, STATUS_LABELS, STATUSES, toCsv, useSaved, type SavedJob, type SavedStatus } from "@/lib/saved";
import { formatDay } from "@/lib/format";

const ORDER: Record<SavedStatus, number> = { offer: 0, interview: 1, applied: 2, saved: 3, rejected: 4 };

function download(jobs: SavedJob[]) {
  const url = URL.createObjectURL(new Blob([toCsv(jobs)], { type: "text/csv;charset=utf-8" }));
  const a = Object.assign(document.createElement("a"), { href: url, download: "co-op-radar-applications.csv" });
  a.click();
  URL.revokeObjectURL(url);
}

export function SavedList() {
  const saved = useSaved();
  const jobs = Object.values(saved).sort(
    (a, b) => ORDER[a.status] - ORDER[b.status] || b.updated_on.localeCompare(a.updated_on),
  );

  if (jobs.length === 0) {
    return (
      <section className="max-w-2xl border-2 border-dashed border-border px-5 py-6">
        <h2 className="text-lg font-black">Nothing saved yet</h2>
        <p className="mt-1 text-muted">
          Press the bookmark on any role to keep it here, then mark it applied when you send your application.
        </p>
        <p className="mt-3">
          <Link href="/" className="inline-flex min-h-11 items-center font-bold text-link underline">
            Browse open roles
          </Link>
        </p>
      </section>
    );
  }

  const counts = STATUSES.map((s) => [s, jobs.filter((j) => j.status === s).length] as const).filter(([, n]) => n > 0);

  return (
    <section aria-labelledby="saved-heading">
      <div className="mb-3 flex flex-wrap items-baseline justify-between gap-3">
        <h2 id="saved-heading" className="text-lg font-black">
          <span className="figures">{jobs.length}</span> {jobs.length === 1 ? "role" : "roles"}
          <span className="ml-3 text-sm font-bold text-muted">
            {counts.map(([s, n]) => `${n} ${STATUS_LABELS[s].toLowerCase()}`).join(" · ")}
          </span>
        </h2>
        <button type="button" onClick={() => download(jobs)} className="min-h-11 text-sm font-bold text-link underline">
          Download as a spreadsheet (CSV)
        </button>
      </div>
      <ul className="border-t-2 border-fg">
        {jobs.map((j) => (
          <li key={j.id} className="grid gap-x-4 gap-y-2 border-b border-border bg-surface px-4 py-3 md:grid-cols-[minmax(0,1fr)_11rem_auto] md:items-center md:px-5">
            <div className="min-w-0">
              <h3 className="font-bold leading-snug">
                <Link href={`/jobs/${j.id}/`} className="hover:text-link hover:underline">
                  {j.title}
                </Link>
              </h3>
              <p className="text-sm text-muted">
                {j.employer}
                {j.terms.length > 0 && ` · ${j.terms.join(" / ")}`} · saved <span className="figures">{formatDay(j.saved_on)}</span>
              </p>
            </div>
            <label className="block">
              <span className="sr-only">Status of {j.title}</span>
              <select
                value={j.status}
                onChange={(e) => setStatus(j.id, e.target.value as SavedStatus)}
                className={`block min-h-11 w-full border-[1.5px] px-2 font-display text-[0.9375rem] font-bold transition-colors ${
                  j.status === "offer" ? "border-go bg-go text-go-fg" : "border-border bg-surface hover:border-fg"
                }`}
              >
                {STATUSES.map((s) => (
                  <option key={s} value={s}>
                    {STATUS_LABELS[s]}
                  </option>
                ))}
              </select>
            </label>
            <div className="flex items-center gap-5">
              {/^https?:\/\//i.test(j.url) && (
                <a href={j.url} target="_blank" rel="noopener noreferrer" className="inline-flex min-h-11 items-center font-bold text-link underline">
                  Apply&nbsp;
                  <ArrowUpRight />
                  <span className="sr-only"> to {j.title} (opens the employer&rsquo;s site)</span>
                </a>
              )}
              <button type="button" onClick={() => removeJob(j.id)} className="min-h-11 text-sm font-bold text-muted underline hover:text-fg">
                Remove<span className="sr-only"> {j.title}</span>
              </button>
            </div>
          </li>
        ))}
      </ul>
      <p className="mt-4 max-w-[58ch] text-sm text-muted">
        Clearing your browser data clears this list. Download it as a spreadsheet to keep a copy.
      </p>
    </section>
  );
}
