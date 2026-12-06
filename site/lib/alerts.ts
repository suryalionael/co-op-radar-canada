/**
 * Email alerts run on Azure (ADR 0011) and are optional: everything about them on the site is hidden
 * unless NEXT_PUBLIC_ALERTS_API is set at build time (the Function App's base URL, ending in /api).
 */
export const ALERTS_API = (process.env.NEXT_PUBLIC_ALERTS_API ?? "").replace(/\/+$/, "");
export const alertsEnabled = ALERTS_API !== "";

/** The alerts page link for a board search, keeping only filters an alert understands. */
export function alertsHref(f: { term?: string; province?: string; duration?: string; track?: string }): string {
  const params = new URLSearchParams();
  if (f.term) params.set("term", f.term);
  if (f.province && f.province !== "REMOTE_CA") params.set("province", f.province);
  if (f.duration && /^\d+$/.test(f.duration)) params.set("months", f.duration);
  if (f.track) params.set("track", f.track);
  const q = params.toString();
  return `/alerts/${q ? `?${q}` : ""}`;
}
