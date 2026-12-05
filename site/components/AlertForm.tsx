"use client";

import { useEffect, useState } from "react";
import { ALERTS_API } from "@/lib/alerts";
import { PROVINCES, TRACKS } from "@/lib/format";

type State = { kind: "idle" | "sending" | "done" | "error"; message?: string };

/** Subscribe form. Nothing is emailed until the address confirms (double opt-in). */
export function AlertForm({ terms, durations }: { terms: string[]; durations: number[] }) {
  const [email, setEmail] = useState("");
  const [term, setTerm] = useState("");
  const [province, setProvince] = useState("");
  const [months, setMonths] = useState("");
  const [track, setTrack] = useState("");
  const [consent, setConsent] = useState(false);
  const [website, setWebsite] = useState(""); // honeypot, hidden from people
  const [state, setState] = useState<State>({ kind: "idle" });

  useEffect(() => {
    const p = new URLSearchParams(window.location.search);
    setTerm(p.get("term") ?? "");
    setProvince(p.get("province") ?? "");
    setMonths(p.get("months") ?? "");
    setTrack(p.get("track") ?? "");
  }, []);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setState({ kind: "sending" });
    try {
      const res = await fetch(`${ALERTS_API}/subscribe`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, consent, website, filters: { term, province, months, track } }),
      });
      const body = (await res.json().catch(() => ({}))) as { message?: string };
      setState(
        res.ok
          ? { kind: "done", message: body.message ?? "Check your inbox to confirm." }
          : { kind: "error", message: body.message ?? "Something went wrong. Try again in a minute." },
      );
    } catch {
      setState({ kind: "error", message: "Couldn't reach the alerts service. Try again in a minute." });
    }
  }

  if (state.kind === "done") {
    return (
      <div role="status" className="border-2 border-go bg-surface p-6">
        <p className="font-display text-xl font-black">Check your inbox.</p>
        <p className="mt-2">
          We sent a link to <strong>{email}</strong>. Click it to turn the alert on. Nothing else is sent until you do.
        </p>
      </div>
    );
  }

  const select = "mt-1 block min-h-11 w-full border-[1.5px] border-border bg-surface px-2 text-base hover:border-fg transition-colors";
  return (
    <form onSubmit={submit} className="space-y-5 border-2 border-fg bg-surface p-5 md:p-6">
      <label className="block">
        <span className="block font-bold">Email</span>
        <input
          type="email"
          required
          autoComplete="email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          className="mt-1 block min-h-12 w-full border-[1.5px] border-fg bg-bg px-3 text-base"
        />
      </label>

      <fieldset className="grid gap-4 sm:grid-cols-2">
        <legend className="mb-2 font-bold">Which postings? Leave any of these as &ldquo;Any&rdquo;.</legend>
        <label className="block text-sm font-bold">
          Term
          <select value={term} onChange={(e) => setTerm(e.target.value)} className={select}>
            <option value="">Any</option>
            {terms.map((t) => (
              <option key={t}>{t}</option>
            ))}
          </select>
        </label>
        <label className="block text-sm font-bold">
          Province
          <select value={province} onChange={(e) => setProvince(e.target.value)} className={select}>
            <option value="">Any</option>
            {Object.entries(PROVINCES)
              .filter(([code]) => code !== "REMOTE_CA")
              .map(([code, name]) => (
                <option key={code} value={code}>
                  {name}
                </option>
              ))}
          </select>
        </label>
        <label className="block text-sm font-bold">
          Length
          <select value={months} onChange={(e) => setMonths(e.target.value)} className={select}>
            <option value="">Any</option>
            {durations.map((d) => (
              <option key={d} value={String(d)}>
                {d} months
              </option>
            ))}
          </select>
        </label>
        <label className="block text-sm font-bold">
          Field
          <select value={track} onChange={(e) => setTrack(e.target.value)} className={select}>
            <option value="">Any</option>
            {Object.entries(TRACKS).map(([key, name]) => (
              <option key={key} value={key}>
                {name}
              </option>
            ))}
          </select>
        </label>
      </fieldset>

      <label className="hidden" aria-hidden="true">
        Website
        <input tabIndex={-1} autoComplete="off" value={website} onChange={(e) => setWebsite(e.target.value)} />
      </label>

      <label className="flex items-start gap-3">
        <input
          type="checkbox"
          required
          checked={consent}
          onChange={(e) => setConsent(e.target.checked)}
          className="mt-1 size-5 shrink-0"
        />
        <span>
          Email me when new postings match. I can unsubscribe with one click from any email.
        </span>
      </label>

      {state.kind === "error" && (
        <p role="alert" className="font-bold text-warning">
          {state.message}
        </p>
      )}

      <button
        type="submit"
        disabled={state.kind === "sending"}
        className="min-h-12 bg-go px-7 font-display text-lg font-extrabold text-go-fg transition-colors hover:bg-fg hover:text-bg disabled:opacity-60"
      >
        {state.kind === "sending" ? "Sending…" : "Send me a confirmation link"}
      </button>
    </form>
  );
}
