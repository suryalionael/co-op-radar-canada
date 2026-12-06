"use client";

import { removeJob, saveJob, useSaved } from "@/lib/saved";
import type { Posting } from "@/lib/types";

/** Bookmark toggle. The saved list lives in this browser only. */
export function SaveButton({
  posting: p,
  size = "row",
}: {
  posting: Pick<Posting, "id" | "title" | "employer" | "url" | "terms">;
  size?: "row" | "page";
}) {
  const saved = useSaved()[p.id];
  const label = saved ? `Saved: remove ${p.title} at ${p.employer} from your list` : `Save ${p.title} at ${p.employer}`;
  return (
    <button
      type="button"
      aria-pressed={Boolean(saved)}
      aria-label={size === "row" ? label : undefined}
      title={size === "row" ? (saved ? "Saved" : "Save") : undefined}
      onClick={() => (saved ? removeJob(p.id) : saveJob(p))}
      className={
        size === "row"
          ? `grid size-11 place-items-center transition-colors ${saved ? "text-go" : "text-muted hover:text-fg"}`
          : `inline-flex min-h-12 items-center gap-2 border-2 px-5 font-display text-base font-extrabold transition-colors ${
              saved ? "border-go bg-surface text-go" : "border-fg bg-surface hover:bg-bg"
            }`
      }
    >
      <BookmarkIcon filled={Boolean(saved)} />
      {size === "page" && (saved ? "Saved to your list" : "Save to your list")}
    </button>
  );
}

function BookmarkIcon({ filled }: { filled: boolean }) {
  return (
    <svg aria-hidden="true" viewBox="0 0 24 24" className="size-5" fill={filled ? "currentColor" : "none"} stroke="currentColor" strokeWidth={2.25} strokeLinejoin="miter">
      <path d="M6 3h12v18l-6-4.5L6 21z" />
    </svg>
  );
}
