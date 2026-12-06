"use client";

// Saved jobs and their application status, kept in this browser only (localStorage). Nothing is
// sent anywhere. Each entry keeps a snapshot of the posting so it stays listed after it closes.
import { useSyncExternalStore } from "react";
import type { Posting } from "./types";

export const STATUSES = ["saved", "applied", "interview", "offer", "rejected"] as const;
export type SavedStatus = (typeof STATUSES)[number];
export const STATUS_LABELS: Record<SavedStatus, string> = {
  saved: "Saved",
  applied: "Applied",
  interview: "Interview",
  offer: "Offer",
  rejected: "Closed",
};

export interface SavedJob {
  id: string;
  title: string;
  employer: string;
  url: string;
  terms: string[];
  status: SavedStatus;
  saved_on: string; // YYYY-MM-DD
  updated_on: string;
}

const KEY = "coopradar.saved.v1";
const EMPTY: Record<string, SavedJob> = {};
let cache: Record<string, SavedJob> | null = null;
const listeners = new Set<() => void>();

function today(): string {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

function read(): Record<string, SavedJob> {
  if (cache) return cache;
  try {
    const parsed = JSON.parse(window.localStorage.getItem(KEY) ?? "{}");
    cache = parsed && typeof parsed === "object" ? (parsed as Record<string, SavedJob>) : {};
  } catch {
    cache = {}; // storage blocked (private mode) or bad JSON: start empty, keep working in memory
  }
  return cache;
}

function write(next: Record<string, SavedJob>) {
  cache = next;
  try {
    window.localStorage.setItem(KEY, JSON.stringify(next));
  } catch {
    // Storage full or blocked: the list still works until the tab closes.
  }
  listeners.forEach((l) => l());
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  const onStorage = (e: StorageEvent) => {
    if (e.key === KEY) {
      cache = null;
      listener();
    }
  };
  window.addEventListener("storage", onStorage); // another tab changed the list
  return () => {
    listeners.delete(listener);
    window.removeEventListener("storage", onStorage);
  };
}

/** Every saved job, keyed by posting id. Empty during the static build and the first render. */
export function useSaved(): Record<string, SavedJob> {
  return useSyncExternalStore(subscribe, read, () => EMPTY);
}

export function saveJob(p: Pick<Posting, "id" | "title" | "employer" | "url" | "terms">, status: SavedStatus = "saved") {
  const all = read();
  const now = today();
  const existing = all[p.id];
  write({
    ...all,
    [p.id]: {
      id: p.id,
      title: p.title,
      employer: p.employer,
      url: p.url,
      terms: p.terms,
      status,
      saved_on: existing?.saved_on ?? now,
      updated_on: now,
    },
  });
}

export function setStatus(id: string, status: SavedStatus) {
  const all = read();
  if (all[id]) write({ ...all, [id]: { ...all[id], status, updated_on: today() } });
}

export function removeJob(id: string) {
  const { [id]: _gone, ...rest } = read();
  write(rest);
}

/** The list as CSV, for a spreadsheet. */
export function toCsv(jobs: SavedJob[]): string {
  const cell = (v: string) => `"${v.replace(/"/g, '""')}"`;
  const rows = jobs.map((j) =>
    [j.title, j.employer, j.terms.join(" / "), STATUS_LABELS[j.status], j.saved_on, j.updated_on, j.url].map(cell).join(","),
  );
  return ["Role,Company,Term,Status,Saved,Updated,Link", ...rows].join("\r\n") + "\r\n";
}
