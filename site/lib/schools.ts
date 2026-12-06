// Work-term rules of some Canadian co-op and internship programs, researched by hand from each
// school's own pages (cited in `source`). Nothing here is fetched. Rules differ by program inside a
// school, so the board says "fits the usual terms", not "approved".
import type { Posting } from "./types";

export interface School {
  id: string;
  name: string;
  /** Work-term lengths the program takes, in months. */
  lengths: number[];
  /** Months a work term starts (1 = January). */
  starts: number[];
  /** What the school calls "Spring": May–Aug (Waterloo) or Jan–Apr (SFU). null when the school doesn't use the word. */
  spring: "may" | "jan" | null;
  note: string;
  source: string;
}

export const SCHOOLS: School[] = [
  {
    id: "waterloo",
    name: "Waterloo co-op",
    lengths: [4, 8],
    starts: [1, 5, 9],
    spring: "may",
    note: "4-month terms; some programs allow one 8-month term (Fall and Winter, or Winter and Spring). Spring is May to August.",
    source: "https://uwaterloo.ca/hire/recruitment-dates",
  },
  {
    id: "ubc",
    name: "UBC co-op",
    lengths: [4, 8, 12, 16],
    starts: [1, 5, 9],
    spring: null,
    note: "Terms in 4-month steps, starting in January, May or September.",
    source: "https://sciencecoop.ubc.ca/prospective/what",
  },
  {
    id: "sfu",
    name: "SFU co-op",
    lengths: [4, 8, 12, 16],
    starts: [1, 5, 9],
    spring: "jan",
    note: "4, 8, 12 and sometimes 16 months. SFU's Spring term is January to April.",
    source: "https://www.sfu.ca/hire/recruit-with-co-op/ready-to-post-a-co-op-job.html",
  },
  {
    id: "uvic",
    name: "UVic co-op",
    lengths: [4, 8, 12, 16],
    starts: [1, 5, 9],
    spring: null,
    note: "Usually 4-month terms; some students are free for 8, 12 or 16 months.",
    source: "https://www.uvic.ca/coopandcareer/co-op/index.php",
  },
  {
    id: "mcmaster-eng",
    name: "McMaster Engineering co-op",
    lengths: [4, 8, 12, 16],
    starts: [1, 5, 9],
    spring: null,
    note: "4 to 16 months, starting in January, May or September.",
    source: "https://www.eng.mcmaster.ca/co-op-career/employers",
  },
  {
    id: "uottawa",
    name: "uOttawa co-op",
    lengths: [4, 8, 12],
    starts: [1, 5, 9],
    spring: null,
    note: "4-month terms; some programs allow 8 or 12 months.",
    source: "https://www.uottawa.ca/about-us/services-employers-partners/hire-coop-student",
  },
  {
    id: "uoft-pey",
    name: "U of T PEY Co-op",
    lengths: [12, 13, 14, 15, 16],
    starts: [5, 9],
    spring: null,
    note: "12 to 16 months in a row, starting in May or September.",
    source: "https://engineeringcareers.utoronto.ca/employer/programataglance/",
  },
  {
    id: "queens-quip",
    name: "Queen's QUIP internship",
    lengths: [12, 13, 14, 15, 16],
    starts: [5, 9],
    spring: null,
    note: "12 to 16 months; most start in May or September.",
    source: "https://careers.queensu.ca/hire-student-or-alum/employers-recruiters/internships",
  },
];

const SEASON_START: Record<string, number> = { Winter: 1, Summer: 5, Fall: 9 };

function startFits(month: number, s: School): boolean {
  // A term that starts a few weeks early (late April for May) still lines up.
  return s.starts.some((m) => m === month || m === (month % 12) + 1);
}

/**
 * True unless something the posting states rules it out for this school: a length the school
 * doesn't take, or a start month that isn't one of its term starts. A posting that doesn't state
 * a length or term stays in: it might fit, so check with the employer.
 */
export function fitsSchool(p: Posting, s: School): boolean {
  const options = p.duration_options_months;
  if (options.length) {
    const ok = p.duration_is_range && options.length === 2
      ? s.lengths.some((l) => l >= options[0] && l <= options[1])
      : options.some((m) => s.lengths.includes(Math.round(m)));
    if (!ok) return false;
  }
  if (p.term_start) return startFits(Number(p.term_start.slice(5, 7)), s);
  if (p.terms.length) return p.terms.some((t) => startFits(SEASON_START[t.split(" ")[0]] ?? 0, s));
  const spring = p.term_status === "ambiguous" && /spring/i.test(p.evidence.term_ambiguous ?? "");
  if (spring && s.spring) return startFits(s.spring === "may" ? 5 : 1, s);
  return true;
}

export const schoolById = (id: string): School | undefined => SCHOOLS.find((s) => s.id === id);
