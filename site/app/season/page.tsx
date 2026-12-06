import type { Metadata } from "next";
import Link from "next/link";
import { getStats } from "@/lib/data";
import { compareTerms, formatDay, PROVINCES, TRACKS, WORK_AUTH_LABELS } from "@/lib/format";
import type { Count } from "@/lib/types";

export const metadata: Metadata = {
  title: "Season so far",
  description: "What the 2027 co-op and internship season looks like: postings per week, terms, lengths, pay and who can apply.",
};

interface Bar {
  label: string;
  n: number;
  value?: string; // shown instead of n, e.g. "$40.00/h"
  note?: string;
  href?: string;
}

/** A ruled list of labelled bars, one series, the number printed at the end of each bar. */
function BarList({ rows, unit }: { rows: Bar[]; unit: string }) {
  const max = Math.max(1, ...rows.map((r) => r.n));
  return (
    <table className="w-full border-collapse text-sm">
      <thead className="sr-only">
        <tr>
          <th scope="col">Item</th>
          <th scope="col">{unit}</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((r) => (
          <tr key={r.label} className="border-b border-border">
            <th scope="row" className="w-[42%] py-2 pr-3 text-left align-middle font-bold">
              {r.href ? (
                <Link href={r.href} className="hover:text-link hover:underline">
                  {r.label}
                </Link>
              ) : (
                r.label
              )}
              {r.note && <span className="block text-xs font-normal text-muted">{r.note}</span>}
            </th>
            <td className="py-2 align-middle">
              <span className="flex items-center gap-2" title={`${r.label}: ${r.value ?? r.n} ${unit}`}>
                <span aria-hidden="true" className="block h-3 bg-go" style={{ width: `${Math.max(2, (r.n / max) * 100) * 0.8}%` }} />
                <span className="figures font-bold">{r.value ?? r.n}</span>
              </span>
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function Section({ id, title, children, note }: { id: string; title: string; note?: string; children: React.ReactNode }) {
  return (
    <section aria-labelledby={id} className="border-t-2 border-fg pt-3">
      <h2 id={id} className="text-xl font-black">
        {title}
      </h2>
      {note && <p className="mt-1 max-w-[58ch] text-sm text-muted">{note}</p>}
      <div className="mt-3">{children}</div>
    </section>
  );
}

const hourly = (n: number) => `$${n.toFixed(2)}/h`;
const months = (m: number) => `${Number.isInteger(m) ? m : m.toFixed(1)} month${m === 1 ? "" : "s"}`;
const share = (n: number, of: number) =>
  !of ? "–" : n > 0 && n / of < 0.005 ? "<1%" : `${Math.round((n / of) * 100)}%`;

export default function SeasonPage() {
  const s = getStats();
  if (!s.since) {
    return (
      <div className="max-w-2xl">
        <h1 className="text-display font-black tracking-[-0.02em]">Season so far</h1>
        <p className="mt-4 text-lg text-muted">No postings collected yet. Numbers appear here after the first daily run.</p>
      </div>
    );
  }
  const thisYear = Number(s.since.slice(0, 4));
  const terms = (s.terms ?? []).filter((t) => Number(t.key.split(" ")[1]) >= thisYear).sort((a, b) => compareTerms(a.key, b.key));
  const lengths = [...(s.lengths ?? [])].sort((a, b) => a.key - b.key);
  const weekly = s.weekly ?? [];
  const weekMax = Math.max(1, ...weekly.map((w) => w.n));
  const yes = (counts?: Count<boolean>[]) => counts?.find((c) => c.key === true)?.n ?? 0;
  const no = (counts?: Count<boolean>[]) => counts?.find((c) => c.key === false)?.n ?? 0;

  return (
    <>
      <div className="grid items-end gap-x-12 gap-y-4 pb-8 md:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)]">
        <h1 className="text-display font-black tracking-[-0.02em]">
          The season, <span className="bg-signal px-2 text-signal-fg [box-decoration-break:clone]">so far.</span>
        </h1>
        <p className="max-w-[46ch] text-lg text-muted">
          Every Canadian student posting we&rsquo;ve seen since{" "}
          <span className="figures">
            {formatDay(s.since)}, {s.since.slice(0, 4)}
          </span>
          , open or closed. Each number is a count of what the postings say.
        </p>
      </div>

      <dl className="grid border-y-2 border-fg sm:grid-cols-2 lg:grid-cols-4">
        {[
          ["Student postings", String(s.postings), `${s.open ?? 0} open now`],
          ["State the length", share(s.length_stated ?? 0, s.postings), `${s.length_stated ?? 0} of ${s.postings}`],
          ["State the pay", share(s.pay_stated ?? 0, s.postings), `${s.pay_stated ?? 0} of ${s.postings}`],
          [
            "Middle hourly pay",
            s.pay_hourly_median != null ? hourly(s.pay_hourly_median) : "–",
            `from ${s.pay_hourly_n ?? 0} postings with an hourly range`,
          ],
        ].map(([label, value, note]) => (
          <div key={label} className="border-b border-border px-1 py-3 last:border-b-0 sm:px-4 lg:border-b-0 lg:border-r lg:last:border-r-0">
            <dt className="plate-type text-xs text-muted">{label}</dt>
            <dd className="figures mt-1 text-3xl font-black">{value}</dd>
            <dd className="text-sm text-muted">{note}</dd>
          </div>
        ))}
      </dl>

      <div className="mt-10 grid gap-x-12 gap-y-10 lg:grid-cols-2">
        <Section
          id="weekly"
          title="New postings each week"
          note="By the week we first saw each posting. The day we first read a company's board is left out, because everything already up looks new that day."
        >
          <figure>
            <div className="flex h-40 items-end gap-1 border-b border-fg" role="img" aria-label={weekly.map((w) => `Week of ${formatDay(w.week)}: ${w.n}`).join("; ")}>
              {weekly.map((w) => (
                <div key={w.week} className="flex h-full flex-1 flex-col items-center justify-end" title={`Week of ${formatDay(w.week)}: ${w.n} new`}>
                  <span className="figures text-xs font-bold">{w.n}</span>
                  <span className="mt-0.5 block w-full max-w-10 bg-go" style={{ height: `${(w.n / weekMax) * 85}%` }} />
                </div>
              ))}
            </div>
            <figcaption className="mt-1 flex gap-1">
              {weekly.map((w) => (
                <span key={w.week} className="figures flex-1 text-center text-[0.6875rem] text-muted">
                  {formatDay(w.week)}
                </span>
              ))}
            </figcaption>
          </figure>
        </Section>

        <Section id="pay" title="Hourly pay by field" note="The middle of each posting's stated hourly range, for fields with at least 3 such postings. US-dollar ranges are left out.">
          {(s.pay_by_track ?? []).length ? (
            <BarList
              unit="dollars an hour"
              rows={(s.pay_by_track ?? []).map((p) => ({
                label: TRACKS[p.key] ?? p.key,
                n: p.median,
                value: hourly(p.median),
                note: `${p.n} postings`,
              }))}
            />
          ) : (
            <p className="text-sm text-muted">Not enough postings state hourly pay yet.</p>
          )}
        </Section>

        <Section id="terms" title="Terms" note="A posting that offers two terms counts in both.">
          <BarList unit="postings" rows={terms.map((t) => ({ label: t.key, n: t.n, href: `/?term=${encodeURIComponent(t.key)}` }))} />
        </Section>

        <Section id="lengths" title="Lengths" note={`From the ${s.length_stated ?? 0} postings that state one. A posting offering 4 or 8 months counts in both.`}>
          <BarList unit="postings" rows={lengths.map((l) => ({ label: months(l.key), n: l.n }))} />
        </Section>

        <Section id="provinces" title="Where">
          <BarList unit="postings" rows={(s.provinces ?? []).map((p) => ({ label: PROVINCES[p.key] ?? p.key, n: p.n }))} />
        </Section>

        <Section id="fields" title="Fields">
          <BarList unit="postings" rows={(s.tracks ?? []).map((t) => ({ label: TRACKS[t.key] ?? t.key, n: t.n }))} />
        </Section>

        <Section id="companies" title="Most postings" note="The ten companies with the most student postings this season.">
          <BarList unit="postings" rows={(s.top_companies ?? []).map((c) => ({ label: c.name, n: c.n, href: `/companies/${c.key}/` }))} />
        </Section>

        <Section id="rules" title="Who can apply, and how they hire" note="What postings say about citizenship, and Ontario's required disclosures. Most postings say nothing.">
          <table className="w-full border-collapse text-sm">
            <tbody>
              {[
                ...(s.work_auth ?? []).map((w) => [WORK_AUTH_LABELS[w.key] ?? w.key, w.n] as const),
                ["Say it's for a job that exists now", yes(s.existing_vacancy)] as const,
                ["Say it isn't for a job that exists now", no(s.existing_vacancy)] as const,
                ["Say AI may screen applications", yes(s.ai_screening)] as const,
                ["Say AI isn't used to screen", no(s.ai_screening)] as const,
              ].map(([label, n]) => (
                <tr key={label} className="border-b border-border">
                  <th scope="row" className="py-2 pr-3 text-left font-bold">
                    {label}
                  </th>
                  <td className="figures py-2 text-right font-bold">{n}</td>
                  <td className="figures w-16 py-2 text-right text-muted">{share(n, s.postings)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Section>
      </div>
    </>
  );
}
