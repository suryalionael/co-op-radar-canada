import assert from "node:assert/strict";
import test from "node:test";
import { bestMatches, matchPosting, trackGaps, type FitPosting } from "../lib/fit.ts";

const p = (id: string, skills: string[] | null | undefined, extra: Partial<FitPosting> = {}): FitPosting => ({
  id,
  title: id,
  employer: "Acme",
  terms: [],
  track: "software",
  first_seen: "2026-12-01",
  skills,
  ...extra,
});

test("match needs three named skills", () => {
  assert.equal(matchPosting(null, ["SQL"]), null);
  assert.equal(matchPosting(undefined, ["SQL"]), null); // data from before this feature
  assert.equal(matchPosting(["SQL", "Git"], ["SQL"]), null);
  assert.deepEqual(matchPosting(["SQL", "Git", "Java"], ["Java", "SQL"]), { have: ["SQL", "Java"], missing: ["Git"] });
});

test("gaps need 15 readable postings, and unreadable ones don't count", () => {
  const some = Array.from({ length: 14 }, (_, i) => p(`a${i}`, ["Java"]));
  assert.deepEqual(trackGaps([...some, p("x", null), p("y", undefined)], "software", []), { readable: 14, gaps: null });
  const enough = [...some, p("b", ["C++", "SQL"]), p("other", ["Java"], { track: "ml_ai" })];
  assert.deepEqual(trackGaps(enough, "software", ["SQL"]), {
    readable: 15,
    gaps: [
      { skill: "Java", n: 14 },
      { skill: "C++", n: 1 },
    ],
  });
});

test("a posting read with no skills counts as readable", () => {
  assert.equal(trackGaps([p("a", [])], "software", []).readable, 1);
});

test("at most 8 gaps, ties by name", () => {
  const skills = ["I", "H", "G", "F", "E", "D", "C", "B", "A"];
  const gaps = trackGaps(Array.from({ length: 15 }, (_, i) => p(`${i}`, skills)), "software", []).gaps;
  assert.deepEqual(gaps?.map((g) => g.skill), ["A", "B", "C", "D", "E", "F", "G", "H"]);
});

test("best matches: share, then number listed, then newest; none without a shared skill", () => {
  const mine = ["SQL", "Git", "Java", "Python"];
  const ids = bestMatches(
    [
      p("half", ["SQL", "Git", "C++", "Rust"]),
      p("none", ["C++", "Rust", "Go"]),
      p("three", ["SQL", "Git", "Java"]),
      p("four", mine),
      p("newer", ["SQL", "Git", "Java"], { first_seen: "2026-12-20" }),
    ],
    mine,
  ).map((m) => m.posting.id);
  assert.deepEqual(ids, ["four", "newer", "three", "half"]);
});

test("at most 10 matches", () => {
  const many = Array.from({ length: 11 }, (_, i) => p(`${i}`, ["SQL", "Git", "Java"]));
  assert.equal(bestMatches(many, ["SQL"]).length, 10);
});
