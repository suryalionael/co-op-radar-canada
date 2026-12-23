// Compares the skills a student lists with the ones postings name. It gives counts and names, never a
// percentage: a posting that says "Python or Java" names both, and a short list may just be incomplete.
import type { Posting } from "./types";

export const MIN_SKILLS = 3; // a posting that names fewer says too little to compare
export const MIN_TRACK = 15; // readable postings a track needs before its skills are ranked
export const MAX_GAPS = 8;
export const MAX_MATCHES = 10;

export type FitPosting = Pick<Posting, "id" | "title" | "employer" | "terms" | "track" | "first_seen" | "skills">;

export interface Match {
  have: string[];
  missing: string[];
}

export interface TrackGaps {
  readable: number; // open postings in the track whose text we have
  gaps: { skill: string; n: number }[] | null; // null: too few to rank
}

export function matchPosting(skills: string[] | null | undefined, mine: string[]): Match | null {
  if (!skills || skills.length < MIN_SKILLS) return null;
  return {
    have: skills.filter((s) => mine.includes(s)),
    missing: skills.filter((s) => !mine.includes(s)),
  };
}

/** The skills a track's open postings name most often that the student doesn't list. */
export function trackGaps(postings: FitPosting[], track: string, mine: string[]): TrackGaps {
  const read = postings.flatMap((p) => (p.track === track && p.skills ? [p.skills] : []));
  if (read.length < MIN_TRACK) return { readable: read.length, gaps: null };
  const counts = new Map<string, number>();
  for (const skill of read.flat()) {
    if (!mine.includes(skill)) counts.set(skill, (counts.get(skill) ?? 0) + 1);
  }
  const gaps = [...counts]
    .map(([skill, n]) => ({ skill, n }))
    .sort((a, b) => b.n - a.n || a.skill.localeCompare(b.skill))
    .slice(0, MAX_GAPS);
  return { readable: read.length, gaps };
}

/** Postings with at least one listed skill: by share of their skills listed, then how many, then newest. */
export function bestMatches(postings: FitPosting[], mine: string[]): { posting: FitPosting; match: Match }[] {
  const share = (m: Match) => m.have.length / (m.have.length + m.missing.length);
  return postings
    .flatMap((posting) => {
      const match = matchPosting(posting.skills, mine);
      return match && match.have.length > 0 ? [{ posting, match }] : [];
    })
    .sort(
      (a, b) =>
        share(b.match) - share(a.match) ||
        b.match.have.length - a.match.have.length ||
        b.posting.first_seen.localeCompare(a.posting.first_seen),
    )
    .slice(0, MAX_MATCHES);
}
