import type { Metadata } from "next";
import { FitChecker } from "@/components/FitChecker";
import { getPostings } from "@/lib/data";
import type { FitPosting } from "@/lib/fit";

export const metadata: Metadata = {
  title: "Check my fit",
  description: "Compare the skills on your resume with the ones open co-op postings name. Read on your device, never uploaded.",
};

export default function FitPage() {
  const postings = getPostings().map(
    ({ id, title, employer, terms, track, first_seen, skills }): FitPosting => ({
      id,
      title,
      employer,
      terms,
      track,
      first_seen,
      skills: skills ?? null,
    }),
  );
  return (
    <>
      <div className="grid items-end gap-x-12 gap-y-4 pb-8 md:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)]">
        <h1 className="text-display font-black tracking-[-0.02em]">
          Check your <span className="bg-signal px-2 text-signal-fg [box-decoration-break:clone]">fit.</span>
        </h1>
        <p className="max-w-[46ch] text-lg text-muted">
          See which skills open postings name that you don&rsquo;t list yet, and which roles name the ones you do.
        </p>
      </div>
      <FitChecker postings={postings} />
    </>
  );
}
