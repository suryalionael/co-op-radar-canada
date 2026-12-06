import type { Metadata } from "next";
import { SavedList } from "@/components/SavedList";

export const metadata: Metadata = {
  title: "Saved jobs",
  description: "The roles you saved and where each application stands. Kept in your browser only.",
};

export default function SavedPage() {
  return (
    <>
      <div className="grid items-end gap-x-12 gap-y-4 pb-8 md:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)]">
        <h1 className="text-display font-black tracking-[-0.02em]">
          Your <span className="bg-signal px-2 text-signal-fg [box-decoration-break:clone]">applications.</span>
        </h1>
        <p className="max-w-[46ch] text-lg text-muted">
          Save roles from the board, then track where each one stands. Your list stays in this browser: no account, and
          nothing is sent to us.
        </p>
      </div>
      <SavedList />
    </>
  );
}
