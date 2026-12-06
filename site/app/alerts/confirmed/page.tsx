import type { Metadata } from "next";
import Link from "next/link";

export const metadata: Metadata = { title: "Email alerts", robots: { index: false } };

export default function Page() {
  return (
    <div className="max-w-xl py-4">
      <h1 className="text-[clamp(1.75rem,1.2rem+2vw,2.5rem)] font-black tracking-[-0.02em]">You&rsquo;re in.</h1>
      <p className="mt-3 text-lg text-muted">Your alert is on. You&rsquo;ll get one email when new postings match, at most once a day. Every email has a one-click unsubscribe link.</p>
      <p className="mt-6 flex flex-wrap gap-x-6">
        <Link href="/" className="inline-flex min-h-11 items-center font-display font-extrabold text-link underline decoration-2 underline-offset-4">
          Back to the jobs
        </Link>
        <Link href="/alerts/" className="inline-flex min-h-11 items-center font-display font-extrabold text-link underline decoration-2 underline-offset-4">
          Email alerts
        </Link>
      </p>
    </div>
  );
}
