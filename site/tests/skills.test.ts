import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { createMatcher, parseSaved, resumeSkills, type SkillDef } from "../lib/skills.ts";

const load = (path: string) => JSON.parse(readFileSync(new URL(path, import.meta.url), "utf-8"));
const defs: SkillDef[] = load("../lib/skills.json");
// tests/test_skills.py runs the same cases, so the pipeline and the browser can't drift apart.
const cases: { text: string; skills: string[] }[] = load("../../tests/fixtures/skill_cases.json");

const names = defs.map((d) => d.name);
const match = createMatcher(defs);
const read = (text: string) => resumeSkills(text, match, names);

for (const c of cases) test(`shared: ${c.text.slice(0, 40)}`, () => assert.deepEqual(match(c.text), c.skills));

test("a name split across lines is found", () => {
  assert.deepEqual(read("Built machine\nlearning models"), ["machine learning"]);
});

test("R and Go at the start of a line or bullet are found", () => {
  assert.deepEqual(read("Skills\nR, Python"), ["R", "Python"]);
  assert.deepEqual(read("• Go\n• Rust"), ["Go", "Rust"]);
  assert.deepEqual(read("- Go\n* C"), ["C", "Go"]);
  assert.deepEqual(read("R\r\nSQL"), ["SQL", "R"]);
  for (const bullet of ["–", "—", "‣", "⁃", "■", "➢", "\uF0B7", "\uF0A7"]) {
    assert.deepEqual(read(`${bullet} Go\n${bullet} R`), ["R", "Go"], `bullet ${bullet}`);
  }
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
