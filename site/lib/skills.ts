// Finds the skills a text names. The dictionary (skills.json) and the rules for reading it are shared
// with pipeline/extract/skills.py; tests/fixtures/skill_cases.json keeps the two in step.

export interface SkillDef {
  name: string;
  exact?: string; // matches as written: "Excel", not "excel in a team"
  any_case?: string;
}

/** Names of the skills in a text, in dictionary order. */
export type Matcher = (text: string) => string[];

export function createMatcher(defs: SkillDef[]): Matcher {
  const compiled = defs.map(({ name, exact, any_case }) => {
    const patterns: RegExp[] = [];
    if (exact) patterns.push(new RegExp(exact));
    if (any_case) patterns.push(new RegExp(any_case, "i"));
    return { name, patterns };
  });
  return (text) => {
    const flat = text.replace(/\s+/g, " ").trim();
    return compiled.filter(({ patterns }) => patterns.some((p) => p.test(flat))).map(({ name }) => name);
  };
}

const LINE_START_BULLET = /^[ \t]*[-*–—][ \t]+/gm;
// \uF0B7 and \uF0A7 are Word's bullets, which its symbol fonts store as private characters.
const BREAK_OR_BULLET = /\r?\n|[•·▪◦●‣⁃■□➢➤\uF0B7\uF0A7]/g;

/**
 * Skills in a resume. The patterns were written for sentences, so a resume is read twice: as it is, for
 * names that wrap onto the next line, and with line breaks and bullets as commas, so "R" or "Go" alone
 * on a line reads as part of a list.
 */
export function resumeSkills(text: string, match: Matcher, names: string[]): string[] {
  const asList = `, ${text.replace(LINE_START_BULLET, ", ").replace(BREAK_OR_BULLET, ", ")}, `;
  const found = new Set([...match(text), ...match(asList)]);
  return names.filter((name) => found.has(name));
}

/** The saved list from storage, in dictionary order. Anything that isn't a skill we know is dropped. */
export function parseSaved(raw: string | null, names: string[]): string[] {
  try {
    const saved: unknown = JSON.parse(raw ?? "[]");
    return Array.isArray(saved) ? names.filter((name) => saved.includes(name)) : [];
  } catch {
    return [];
  }
}
