import type { Metadata } from "next";
import Link from "next/link";
import { AlertForm } from "@/components/AlertForm";
import { alertsEnabled } from "@/lib/alerts";
import { getPostings } from "@/lib/data";
import { compareTerms } from "@/lib/format";

export const metadata: Metadata = {
  title: "Email alerts",
  description: "Get one email when new co-op and internship postings match your term, province and length.",
};

export default function AlertsPage() {
  const postings = getPostings();
  const year = new Date().getFullYear();
  const terms = [...new Set(postings.flatMap((p) => p.terms))]
    .filter((t) => Number(t.split(" ")[1]) >= year)
    .sort(compareTerms);
  const durations = [...new Set(postings.flatMap((p) => p.duration_options_months))]
    .filter((d) => Number.isInteger(d))
    .sort((a, b) => a - b);

  return (
    <div className="max-w-2xl">
      <h1 className="text-display font-black tracking-[-0.02em]">
        New postings, <span className="bg-signal px-2 text-signal-fg [box-decoration-break:clone]">in your inbox.</span>
      </h1>
      <p className="mt-4 max-w-[54ch] text-lg text-muted">
        Pick the term, province and length your school needs. When new postings match, we send one email, at most
        once a day.
      </p>

      <div className="mt-8">
        {alertsEnabled ? (
          <AlertForm terms={terms} durations={durations} />
        ) : (
          <p className="border-2 border-dashed border-border p-6">
            Email alerts aren&rsquo;t switched on yet. Until then, the{" "}
            <Link href="/" className="font-bold text-link underline">
              board
            </Link>{" "}
            is updated every morning.
          </p>
        )}
      </div>

      <section aria-labelledby="privacy" className="mt-10 max-w-[58ch] text-sm text-muted">
        <h2 id="privacy" className="text-base font-black text-fg">
          What we keep
        </h2>
        <p className="mt-2">
          Your email address, the filters you chose, and when you signed up, confirmed and were last emailed. Nothing
          else, and it is never shared. Unsubscribing deletes all of it. Emails are sent with Microsoft Azure
          Communication Services and have no tracking pixels or tracked links.
        </p>
      </section>
    </div>
  );
}
