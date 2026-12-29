# Check My Fit Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let a student compare the skills on their resume with the skills open postings name, entirely in their browser.

**Architecture:** One JSON dictionary is read by the Python pipeline, which adds `skills` to each posting in `postings.json`, and by the browser, which reads the resume. Pure TypeScript modules do the matching; a small `localStorage` store holds the skill names; `/fit/` and the job pages render the result.

**Tech Stack:** Python 3.12, DuckDB, pytest; Next.js 16 static export, React 19, TypeScript, `node --test`; `pdfjs-dist` 6.5.438.

**Spec:** `docs/superpowers/specs/2026-12-23-check-my-fit-design.md`

## Global Constraints

- The resume, its text and its skills are never sent anywhere: no fetch, no URL parameter, no analytics event.
- No fit percentage anywhere. Say "you don't list", never "you lack". Say a posting "names" a skill, never "requires".
- Match needs at least 3 named skills; track gaps need at least 15 readable open postings; at most 8 gaps and 10 matches.
- PDF only, 5 MB and 10 pages at most. The PDF reader is self-hosted and loaded only when a file is picked.
- `skills: null` (or absent) means not readable; `[]` means read, none found.
- The only new runtime dependency is `pdfjs-dist` at exactly `6.5.438`.
- UI goes through the impeccable skill and follows `DESIGN.md`; WCAG AA in both themes, keyboard usable, 375px wide.
- Commits are authored by Lio, with no Claude trailer. Stage files by path: the working folder holds unrelated untracked files, including `skills_gap_analyzer/`.

## Review Focus

1. A skill name split across two resume lines ("machine / learning") should still be found. (Task 2)
2. "R" or "Go" at the start of a line or after a bullet should be found; "Go to market" should not. (Task 2)
3. A locked, damaged or scanned PDF should give a plain message and leave the paste box usable. (Task 4)
4. Saved skills that are corrupt, or no longer in the dictionary, should be dropped without breaking the page. (Task 2)
5. A `postings.json` written before this change has no `skills`; pages should treat it as not readable, not crash. (Task 3)

## Files

| File | Responsibility |
|---|---|
| `site/lib/skills.json` | The dictionary: 99 skills, one source for both languages |
| `pipeline/extract/skills.py` | Skills a posting names |
| `pipeline/build_site_data.py` | Adds `skills` to each posting |
| `tests/fixtures/skill_cases.json` | Cases both test suites run |
| `site/lib/skills.ts` | Skills in a text or a resume; validating saved names |
| `site/lib/fit.ts` | Match, gaps and ranking |
| `site/lib/mySkills.ts` | The browser store |
| `site/lib/resume.ts` | PDF to text |
| `site/components/FitChecker.tsx`, `site/app/fit/page.tsx` | The page |
| `site/components/JobFit.tsx` | The line on a job page |

---

### Task 1: One dictionary, and skills in `postings.json`

**Files:**
- Create: `site/lib/skills.json`, `pipeline/extract/skills.py`, `tests/fixtures/skill_cases.json`, `tests/test_skills.py`
- Modify: `pipeline/build_site_data.py`, `tests/test_build_site_data.py`

**Interfaces:**
- Consumes: `pipeline.text.html_to_text(raw: str) -> str`; the patterns in `git show origin/analytics-accuracy:pipeline/extract/skills.py`.
- Produces: `extract_skills(title: str, description: str, employer: str = "") -> list[str]`; `skills.json` as `[{"name": str, "exact"?: str, "any_case"?: str}]`; `skill_cases.json` as `[{"text": str, "skills": list[str]}]`; `skills: list[str] | null` on every posting.

- [ ] **Step 1: Write `skill_cases.json`** from the branch's `tests/test_skills.py` parameters (the 9 found cases and the 4 everyday-word cases with `[]`), plus:

```json
{"text": "Python\u00a0, R", "skills": ["R", "Python"]},
{"text": "Éxcel and Excel", "skills": ["Excel"]}
```

- [ ] **Step 2: Write the failing tests** in `tests/test_skills.py`

```python
CASES = json.loads((Path(__file__).parent / "fixtures" / "skill_cases.json").read_text(encoding="utf-8"))


def test_dictionary_is_valid() -> None:
    names = [s["name"] for s in SKILLS]
    assert len(names) == len(set(names)) == 99
    assert all(s.keys() <= {"name", "exact", "any_case"} and len(s) >= 2 for s in SKILLS)
    assert "(?i" not in json.dumps(SKILLS)  # not every browser supports inline flags


@pytest.mark.parametrize("case", CASES, ids=lambda c: c["text"][:40])
def test_shared_cases(case: dict[str, Any]) -> None:
    assert extract_skills("", case["text"]) == case["skills"]


def test_employer_name_is_not_a_skill() -> None:
    text = "Join Snowflake. Our Snowflake platform. SQL required."
    assert extract_skills("Intern", text, employer="Snowflake") == ["SQL"]


def test_title_counts_too() -> None:
    assert extract_skills("Python Developer Co-op", "") == ["Python"]
```

- [ ] **Step 3: Run and see them fail.** Run: `pytest tests/test_skills.py -q`. Expected: import error for `pipeline.extract.skills`.

- [ ] **Step 4: Create `site/lib/skills.json`** from the branch's `SKILLS`, same names and order. A top-level alternative wrapped whole in `(?i:...)` goes, unwrapped, in `any_case`; the rest go in `exact`; several are joined with `|`. Expand the two f-string helpers `_LIST_BEFORE` and `_LIST_AFTER`.

- [ ] **Step 5: Implement `pipeline/extract/skills.py`.** `SKILLS` is loaded from the JSON file. Compile with `re.ASCII` (plus `re.IGNORECASE` for `any_case`), so `\b` and `\w` mean what they do in JavaScript. Join title and description with a newline, collapse `\s+` to one space with a Unicode pattern, strip, then search. Return names in dictionary order. Skip a skill whose casefolded name equals the employer's name casefolded with spaces removed.

- [ ] **Step 6: Run.** `pytest tests/test_skills.py -q`. Expected: all pass.

- [ ] **Step 7: Write the failing build test** in `tests/test_build_site_data.py`, using its `setup`, `posting` and `put_description` helpers

```python
def test_skills_come_from_published_descriptions_only(tmp_path: Path) -> None:
    processed, out, employers = setup(tmp_path)
    data_root, descriptions = tmp_path / "data-branch", tmp_path / "descriptions"
    write_postings(
        [
            posting("read", description_hash="h1"),
            posting("none", description_hash="h2"),
            posting("notext", description_hash="missing"),
            posting("feed", description_hash="h1", source=Source.deloitte),
        ],
        processed / "postings.parquet",
    )
    put_description(data_root, "h1", "<ul><li>Python</li><li>SQL</li></ul>")
    put_description(data_root, "h2", "<p>Join our team.</p>")
    build(processed, out, employers, tmp_path / "none.jsonl", data_root=data_root, descriptions_dir=descriptions)
    skills = {p["id"]: p["skills"] for p in json.loads((out / "postings.json").read_text())}
    assert skills == {"read": ["SQL", "Python"], "none": [], "notext": None, "feed": None}
```

- [ ] **Step 8: Run and see it fail** with `KeyError: 'skills'`.

- [ ] **Step 9: Implement `add_skills(postings: list[dict[str, Any]], descriptions_dir: Path) -> None`** in `build_site_data.py`. For each posting, read `<id>.html` if it exists and set `skills` with `extract_skills(title, html_to_text(text), employer)`; otherwise set `None`. Call it in `build()` after the `write_descriptions` block, so it also works when there is no data checkout. Existing tests that call `build()` without `descriptions_dir` must not depend on real files: their ids don't exist there, so they get `None`.

- [ ] **Step 10: Run all checks.** `pytest -q && mypy && ruff check pipeline tests && ruff format --check pipeline tests`. Expected: all pass.

- [ ] **Step 11: Commit** the six files: `Skills: one dictionary for the pipeline and the site, and skills on each posting`

---

### Task 2: Read skills in the browser

**Files:**
- Create: `site/lib/skills.ts`, `site/tests/skills.test.ts`
- Modify: `site/package.json`, `site/tsconfig.json`, `.github/workflows/ci.yml`

**Interfaces:**
- Consumes: `skills.json`, `tests/fixtures/skill_cases.json`.
- Produces:

```ts
export interface SkillDef { name: string; exact?: string; any_case?: string }
export type Matcher = (text: string) => string[];
export function createMatcher(defs: SkillDef[]): Matcher;                 // dictionary order
export function resumeSkills(text: string, match: Matcher, names: string[]): string[]; // dictionary order
export function parseSaved(raw: string | null, names: string[]): string[];
```

- [ ] **Step 1: Set up the test runner.** Add `"test": "node --test \"tests/*.test.ts\""` to scripts and `"allowImportingTsExtensions": true` to `tsconfig.json`; add `- run: npm test` after typecheck in the CI `site` job. Node 22.18 and later runs TypeScript directly, so no test package is needed. Modules under test use only `import type` for local imports; tests read `skills.json` with `readFileSync`.

- [ ] **Step 2: Write the failing tests** in `site/tests/skills.test.ts`, with `match = createMatcher(defs)` and `read = (t) => resumeSkills(t, match, names)`

```ts
for (const c of cases) test(`shared: ${c.text.slice(0, 40)}`, () => assert.deepEqual(match(c.text), c.skills));

test("a name split across lines is found", () => assert.deepEqual(read("Built machine\nlearning models"), ["machine learning"]));
test("R and Go at the start of a line or bullet are found", () => {
  assert.deepEqual(read("Skills\nR, Python"), ["R", "Python"]);
  assert.deepEqual(read("• Go\n• Rust"), ["Go", "Rust"]);
  assert.deepEqual(read("R\nSQL"), ["SQL", "R"]);
});
test("everyday words at the start of a line are not skills", () => {
  assert.deepEqual(read("Go to market lead\nExcel at teamwork"), []);
});
test("saved names: bad JSON, wrong types, unknown and repeated names are dropped", () => {
  assert.deepEqual(parseSaved("{oops", names), []);
  assert.deepEqual(parseSaved(null, names), []);
  assert.deepEqual(parseSaved('{"a":1}', names), []);
  assert.deepEqual(parseSaved('["SQL","Gone",3,"SQL"]', names), ["SQL"]);
});
```

- [ ] **Step 3: Run and see them fail.** Run in `site/`: `npm test`. Expected: cannot find `lib/skills.ts`.

- [ ] **Step 4: Implement `site/lib/skills.ts`.** `createMatcher` collapses `\s+` to a space and trims, like the Python. `resumeSkills` is the union of two passes: the text as is, and the text with each line break or bullet (`•`, `·`, `▪`, `◦`, `●`, or a line-leading `-` or `*`) replaced by `", "`, with `", "` added at both ends.

- [ ] **Step 5: Run.** `npm test && npm run typecheck`. Expected: pass.

- [ ] **Step 6: Commit**: `Site: read skills from text with the shared dictionary`

---

### Task 3: Match and gaps

**Files:**
- Create: `site/lib/fit.ts`, `site/tests/fit.test.ts`
- Modify: `site/lib/types.ts`

**Interfaces:**
- Produces: on `Posting`, `skills?: string[] | null;` with the comment `// named in the published description; null when we have no text. Absent in older data.` In `fit.ts`:

```ts
export const MIN_SKILLS = 3, MIN_TRACK = 15, MAX_GAPS = 8, MAX_MATCHES = 10;
export type FitPosting = Pick<Posting, "id" | "title" | "employer" | "terms" | "track" | "first_seen" | "skills">;
export interface Match { have: string[]; missing: string[] }
export interface TrackGaps { readable: number; gaps: { skill: string; n: number }[] | null } // null: too few to rank
export function matchPosting(skills: string[] | null | undefined, mine: string[]): Match | null;
export function trackGaps(postings: FitPosting[], track: string, mine: string[]): TrackGaps;
export function bestMatches(postings: FitPosting[], mine: string[]): { posting: FitPosting; match: Match }[];
```

- [ ] **Step 1: Write the failing tests.** `p(id, skills, extra = {})` builds a `FitPosting` with track `"software"` and `first_seen` `"2026-12-01"`

```ts
test("match needs three named skills", () => {
  assert.equal(matchPosting(null, ["SQL"]), null);
  assert.equal(matchPosting(undefined, ["SQL"]), null); // data from before this feature
  assert.equal(matchPosting(["SQL", "Git"], ["SQL"]), null);
  assert.deepEqual(matchPosting(["SQL", "Git", "Java"], ["Java", "SQL"]), { have: ["SQL", "Java"], missing: ["Git"] });
});
test("gaps need 15 readable postings, and unreadable ones don't count", () => {
  const some = [...Array(14)].map((_, i) => p(`a${i}`, ["Java"]));
  assert.deepEqual(trackGaps([...some, p("x", null)], "software", []), { readable: 14, gaps: null });
  const enough = [...some, p("b", ["C++", "SQL"])];
  assert.deepEqual(trackGaps(enough, "software", ["SQL"]), {
    readable: 15, gaps: [{ skill: "Java", n: 14 }, { skill: "C++", n: 1 }],
  });
});
test("a posting read with no skills counts as readable", () => {
  assert.equal(trackGaps([p("a", [])], "software", []).readable, 1);
});
test("best matches: share, then number listed, then newest; none without a shared skill", () => {
  const mine = ["SQL", "Git", "Java", "Python"];
  const ids = bestMatches([
    p("half", ["SQL", "Git", "C++", "Rust"]), p("none", ["C++", "Rust", "Go"]),
    p("three", ["SQL", "Git", "Java"]), p("four", mine),
    p("newer", ["SQL", "Git", "Java"], { first_seen: "2026-12-20" }),
  ], mine).map((m) => m.posting.id);
  assert.deepEqual(ids, ["four", "newer", "three", "half"]);
});
```

Also assert that 9 distinct gap skills return 8, and 11 matching postings return 10.

- [ ] **Step 2: Run and see them fail.** `npm test`. Expected: cannot find `lib/fit.ts`.
- [ ] **Step 3: Implement.** `have` and `missing` keep the posting's order. Gaps sort by `n` descending, then name. Remaining ties in `bestMatches` keep input order.
- [ ] **Step 4: Run.** `npm test && npm run typecheck`. Expected: pass.
- [ ] **Step 5: Commit**: `Site: match a skill list with postings and rank a track's gaps`

---

### Task 4: Read a PDF on the device

**Files:**
- Create: `site/lib/resume.ts`, `site/tests/resume.test.ts`
- Modify: `site/package.json`, `site/package-lock.json`

**Interfaces:**
- Produces:

```ts
export type ResumeProblem = "not_pdf" | "too_big" | "too_long" | "locked" | "scanned" | "unreadable";
export class ResumeError extends Error { problem: ResumeProblem }
export const RESUME_MESSAGES: Record<ResumeProblem, string>;
export async function readPdfBytes(data: Uint8Array): Promise<string>; // throws ResumeError
export async function readPdf(file: File): Promise<string>;            // what the page calls
```

- [ ] **Step 1: Install.** `npm install --save-exact pdfjs-dist@6.5.438`
- [ ] **Step 2: Write the failing tests.** Build PDFs in the test with a small `makePdf(pages: string[][]): Uint8Array` helper (one Helvetica text line per string, correct xref offsets).

```ts
const problem = (p: ResumeProblem) => (e: unknown) => e instanceof ResumeError && e.problem === p;
const long = "Python developer with SQL and Git experience at Acme";

test("text keeps its line breaks", async () => {
  const text = await readPdfBytes(makePdf([[long, "R, Tableau"]]));
  assert.match(text, /Acme\s*\n\s*R, Tableau/);
});
test("problems are named", async () => {
  await assert.rejects(readPdfBytes(new TextEncoder().encode("PK not a pdf")), problem("not_pdf"));
  await assert.rejects(readPdfBytes(new Uint8Array(5 * 1024 * 1024 + 1)), problem("too_big"));
  await assert.rejects(readPdfBytes(makePdf([[]])), problem("scanned"));
  await assert.rejects(readPdfBytes(makePdf(Array(11).fill([long]))), problem("too_long"));
  await assert.rejects(readPdfBytes(new TextEncoder().encode("%PDF-1.7\nbroken")), problem("unreadable"));
});
test("a locked PDF is named", () => assert.equal(problemOf({ name: "PasswordException" }), "locked"));
```

- [ ] **Step 3: Run and see them fail.** `npm test`.
- [ ] **Step 4: Implement.** Check size, then the `%PDF-` signature in the first 1024 bytes, then import `pdfjs-dist/legacy/build/pdf.mjs` dynamically (the legacy build supports older browsers). Join text items, adding `\n` where `hasEOL` is true and between pages. Fewer than 50 non-space characters means `scanned`. Export `problemOf(error: unknown): ResumeProblem` for pdf.js errors: `PasswordException` is `locked`, anything else `unreadable`. Destroy the document in `finally`. `readPdf` checks `file.size` before reading, and sets `GlobalWorkerOptions.workerSrc` to `new URL("pdfjs-dist/legacy/build/pdf.worker.min.mjs", import.meta.url).toString()`; `readPdfBytes` doesn't, so Node uses its built-in fallback.

Messages, exactly:

| Problem | Message |
|---|---|
| `not_pdf` | That isn't a PDF. Save your resume as a PDF, or paste its text. |
| `too_big` | That file is over 5 MB. Try a smaller PDF, or paste your resume's text. |
| `too_long` | That PDF has more than 10 pages. Paste the text you want us to read. |
| `locked` | That PDF has a password. Save a copy without one, or paste your resume's text. |
| `scanned` | We couldn't find text in that PDF. It may be a scan. Paste your resume's text instead. |
| `unreadable` | We couldn't read that PDF. Paste your resume's text instead. |

- [ ] **Step 5: Run.** `npm test && npm run typecheck && npm run build:sample`. Expected: pass, and `find out -name "*pdf.worker*"` lists a file, so the worker is served from our site.
- [ ] **Step 6: Commit**: `Site: read a PDF resume on the device`

---

### Task 5: The `/fit/` page

**Files:**
- Create: `site/lib/mySkills.ts`, `site/components/FitChecker.tsx`, `site/app/fit/page.tsx`
- Modify: `site/components/Nav.tsx`, `site/sample-data/postings.json`

**Interfaces:**
- Consumes: Tasks 2 to 4.
- Produces: `useMySkills(): string[]`, `setMySkills(names: string[]): void`, `SKILL_NAMES: string[]`, `matchSkills: Matcher` from `mySkills.ts`.

- [ ] **Step 1: Implement `mySkills.ts`** on the pattern of `site/lib/saved.ts` (`useSyncExternalStore`, cached read, `storage` event, in-memory fallback when storage is blocked), key `coopradar.skills.v1`, reading through `parseSaved`. `setMySkills([])` removes the key. Names are kept in dictionary order.

- [ ] **Step 2: Add sample data.** Give every posting in `sample-data/postings.json` a `skills` value covering: three or more skills, one skill, `[]` and `null`. If the file has fewer than four postings, cover as many as it has, in that order.

- [ ] **Step 3: Build the page** with the impeccable skill. `page.tsx` is a server component that passes `FitPosting[]` (only those fields) to `<FitChecker postings={...} />`; add `{ href: "/fit/", label: "My fit" }` to the nav after Saved. Behaviour:
  - A PDF picker and a paste box with a "Find my skills" button. While a PDF is read, say "Reading your resume…" in a live region and disable the picker. Errors show the Task 4 message in a `role="alert"`.
  - Found skills are added to the list, not swapped for it. The file input and paste box are cleared afterwards. If nothing was found: "We didn't find any skills from our list. Add them below."
  - Skills are chips with a remove button named "Remove Python". "Add a skill" offers only `SKILL_NAMES`. "Clear" empties the list.
  - Under the list: "Read on this device. Your resume is never uploaded. We keep only this list, in your browser."
  - A track select of tracks that have open postings, starting on the one with the most readable postings. The heading reads "Software · 27 postings we could read". With `gaps: null`: "We could read only 6 of these postings, too few to rank skills."
  - "Best matches" links each title to `/jobs/<id>/` and shows "4 of 5 skills" with Have and Missing lists. With no match: "No open posting we could read names a skill you list."
  - With no skills listed, show the input and a sentence on what the page does, but no gaps or matches.
  - A note at the end: "We could read N of M open postings. A posting that says “Python or Java” names both, so a missing skill isn't always required. Skills are found with simple rules from a list of 99 and can be missed."

- [ ] **Step 4: Check it builds.** `npm test && npm run typecheck && npm run build:sample && npm run build`. Expected: pass.

- [ ] **Step 5: Check it in a browser** with `npm run dev:sample`: paste text; upload a text PDF, a scanned PDF and a `.docx` renamed to `.pdf`; reload and confirm the list stays; Clear; do it all by keyboard; repeat at 375px and in dark mode. In the network panel, confirm no request carries resume text or skill names, and that the PDF reader loads only after a file is picked.

- [ ] **Step 6: Commit**: `Site: Check my fit page`

---

### Task 6: Job pages, documents and release

**Files:**
- Create: `site/components/JobFit.tsx`, `docs/decisions/0014-resume-skills-in-the-browser.md`
- Modify: `site/app/jobs/[id]/page.tsx`, `site/app/about/page.tsx`, `PRODUCT.md`

**Interfaces:**
- Consumes: `matchPosting`, `useMySkills`.
- Produces: `<JobFit skills={p.skills ?? null} />`

- [ ] **Step 1: Build `JobFit`** and place it after the "What the posting says" section:
  - Skills listed and a match: "You list 4 of the 5 skills this posting names", the two lists, and an "Edit my skills" link to `/fit/`.
  - Skills listed, no match: "Not enough skill detail to compare."
  - No skills listed, posting names 3 or more: "This posting names 5 skills we track. Check my fit", linked to `/fit/`.
  - No skills listed, fewer than 3 or not readable: nothing.
- [ ] **Step 2: About page.** Add to "Tools for your search": "**My fit** compares the skills on your resume with the ones open postings name. Your resume is read on your device and never uploaded; only the list of skills is kept, in your browser."
- [ ] **Step 3: ADR 0014 and PRODUCT.md.** The ADR follows the format of 0010 and records: reading in the browser, the shared dictionary, the `pdfjs-dist` dependency, the thresholds, and that skills come only from published descriptions (with the Workday and Deloitte question left open). In `PRODUCT.md`, add "How do my skills compare?" to the questions the site answers and change "three questions" to "four".
- [ ] **Step 4: Run every check.** `ruff check pipeline scripts tests cloud && ruff format --check pipeline scripts tests cloud && mypy && pytest -q`, then in `site/`: `npm test && npm run typecheck && npm run build:sample && npm run build`. Expected: all pass.
- [ ] **Step 5: Check the four job-page states** in a browser with `npm run dev:sample`, in light and dark and at 375px.
- [ ] **Step 6: Commit**: `Site: show my fit on job pages; ADR 0014`
- [ ] **Step 7: Release, only with Lio's go-ahead.** Open a pull request. After merge, run the Daily workflow by hand: until it has run, live postings have no `skills` and the page says it could read 0 postings. Then confirm on the live site that `/data/postings.json` has `skills` and that `/fit/` shows today's counts.
