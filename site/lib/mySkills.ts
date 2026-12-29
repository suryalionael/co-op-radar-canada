"use client";

// The skills a student lists, kept in this browser only (localStorage). Only the names are stored, never
// the resume they came from, and nothing is sent anywhere.
import { useSyncExternalStore } from "react";
import { createMatcher, parseSaved, type SkillDef } from "./skills.ts";
import dictionary from "./skills.json" with { type: "json" };

export const SKILL_NAMES: string[] = dictionary.map((s) => s.name);
export const matchSkills = createMatcher(dictionary as SkillDef[]);

const KEY = "coopradar.skills.v1";
const EMPTY: string[] = [];
let cache: string[] | null = null;
const listeners = new Set<() => void>();

function read(): string[] {
  if (cache) return cache;
  try {
    cache = parseSaved(window.localStorage.getItem(KEY), SKILL_NAMES);
  } catch {
    cache = []; // storage blocked (private mode): keep working in memory
  }
  return cache;
}

export function setMySkills(names: string[]) {
  cache = SKILL_NAMES.filter((name) => names.includes(name));
  try {
    if (cache.length) window.localStorage.setItem(KEY, JSON.stringify(cache));
    else window.localStorage.removeItem(KEY);
  } catch {
    // Storage full or blocked: the list still works until the tab closes.
  }
  listeners.forEach((l) => l());
}

let clears = 0;

/** Forget the list, and drop the result of any resume still being read. */
export function clearMySkills() {
  clears += 1;
  setMySkills([]);
}

/**
 * Call when a resume starts being read; call the result with the skills found. They join the list as it is
 * by then, so edits made during the read are kept. Returns false, adding nothing, if the list was cleared.
 */
export function skillAdder(): (names: string[]) => boolean {
  const startedAt = clears;
  return (names) => {
    if (clears !== startedAt) return false;
    setMySkills([...read(), ...names]);
    return true;
  };
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  const onStorage = (e: StorageEvent) => {
    if (e.key === KEY || e.key === null) {
      if (cache?.length && !e.newValue) clears += 1; // cleared in another tab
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

/** The listed skills, in dictionary order. Empty during the static build and the first render. */
export function useMySkills(): string[] {
  return useSyncExternalStore(subscribe, read, () => EMPTY);
}
