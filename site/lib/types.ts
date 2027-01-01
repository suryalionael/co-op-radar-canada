// Shapes of the JSON written by pipeline/build_site_data.py. Keep in sync with it.

export type TermStatus = "stated" | "ambiguous" | "not_stated";
export type DurationStatus = "stated" | "inferred_from_dates" | "not_stated";
export type RemoteMode = "onsite" | "hybrid" | "remote" | "unknown";

export interface Evidence {
  term?: string;
  term_context?: string;
  term_dates?: string;
  term_ambiguous?: string; // e.g. "Spring 2027": named in the posting but means different months at different schools
  duration?: string;
  duration_context?: string;
  pay?: string; // the amounts as written, e.g. "$34-$36/hour CAD"
  pay_context?: string;
  work_auth?: string; // the sentence that says who may apply
  vacancy?: string; // Ontario disclosure: is this an existing vacancy
  ai_screening?: string; // Ontario disclosure: is AI used to screen applicants
}

export interface Count<K = string> {
  key: K;
  n: number;
}

/** stats.json: the season so far, from every Canadian student posting at a listed company. */
export interface SeasonStats {
  since: string | null;
  postings: number;
  open?: number;
  weekly?: { week: string; n: number }[];
  terms?: Count[];
  lengths?: Count<number>[];
  length_stated?: number;
  provinces?: Count[];
  tracks?: Count[];
  pay_stated?: number;
  pay_hourly_median?: number | null;
  pay_hourly_n?: number;
  pay_by_track?: { key: string; median: number; n: number }[];
  work_auth?: Count<WorkAuth>[];
  existing_vacancy?: Count<boolean>[];
  ai_screening?: Count<boolean>[];
  top_companies?: { key: string; name: string; n: number }[];
}

/** Who may apply, read from the posting. Absent when the posting doesn't say. */
export type WorkAuth = "citizen_pr" | "clearance" | "no_sponsorship" | "export_control";

export interface Posting {
  id: string;
  source: string;
  employer_id: string;
  employer: string;
  sector: string | null;
  title: string;
  url: string;
  location_raw: string;
  province: string;
  provinces: string[];
  remote: RemoteMode;
  term: string | null;
  terms: string[];
  term_status?: TermStatus | null; // absent in older data
  flag_term_in_past?: boolean; // every stated term had ended before the posting date
  term_start: string | null;
  term_end: string | null;
  duration_options_months: number[];
  duration_is_range?: boolean; // the options are the two ends of a stated range ("4–16 months")
  duration_status: DurationStatus;
  track: string;
  first_seen: string;
  last_seen: string;
  evidence: Evidence;
  // Facts read from the posting text; null when it doesn't say. Absent in older data.
  pay_min?: number | null;
  pay_max?: number | null;
  pay_period?: "hour" | "week" | "month" | "year" | null;
  pay_currency?: "CAD" | null;
  work_auth?: WorkAuth | null;
  existing_vacancy?: boolean | null;
  ai_screening?: boolean | null;
  /** Earlier postings at the same company with the same title (without term, year, length). */
  reposts?: { count: number; since: string } | null;
  /** Skills named in the published description; null when we have no text. Absent in older data. */
  skills?: string[] | null;
}

export interface ProgramStatus {
  program_id: string;
  employer_id: string;
  name: string;
  url: string;
  last_checked: string | null;
  last_fetch_ok: boolean;
  /** False while no check has ever loaded the page, so there is nothing to compare yet. Absent in older data. */
  ever_read?: boolean;
  last_changed: string | null;
  change_excerpt: string | null;
  expected_open: string | null;
  expected_open_src: string | null;
}

export interface ProgramChange {
  program_id: string;
  changed_on: string;
  change_excerpt: string;
  kind: "content_change" | "manual_note";
}

export interface ProgramsData {
  programs: ProgramStatus[];
  changes: ProgramChange[];
}

export interface Meta {
  data_as_of: { postings: string | null; programs: string | null };
  counts: {
    open_student_postings: number;
    duration_stated: number;
    duration_from_dates: number;
    employers_with_postings: number;
    employer_boards_tracked: number;
    programs_watched: number;
    companies?: number; // absent in older data
    new_today?: number;
    pay_stated?: number;
  };
}

export interface HiringWindow {
  months: number[]; // 12 counts of posting dates, January first
  start: number; // 1–12
  end: number; // 1–12, may be before start when the window wraps across December
  n_dates: number;
  years: [number, number];
  source: "researched" | "postings"; // researched = months someone looked up; no counts behind them
}

export type CompanyBadge = "open" | "soon" | "quiet";

export interface Company {
  slug: string;
  name: string;
  sector: string | null;
  board_url: string | null;
  open_count: number;
  posting_ids: string[];
  program_ids: string[]; // program-watch pages for this company, if any
  window: HiringWindow | null;
  basis: string; // "Researched", or e.g. "from 6 postings, 2025–2026"; empty when there are no dates
  website: string; // "" when blank
  careers_url: string;
  hiring_note: string; // shown with researched months
  hiring_source: string; // a https link or a short note on where the months came from
  badge: CompanyBadge;
  /** Median days a closed student posting stayed up, from `closed` postings (3 or more). */
  typical_open?: { days: number; closed: number } | null;
}

/** A listing from Adzuna's job search (ADR 0015). Shown in its own section, never counted anywhere. */
export interface AdzunaListing {
  id: string;
  title: string;
  company: string;
  location: string | null;
  posted: string | null; // YYYY-MM-DD
  url: string; // Adzuna's redirect link
}
