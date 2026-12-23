import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";
import { clearMySkills, setMySkills, skillAdder } from "../lib/mySkills.ts";

const KEY = "coopradar.skills.v1";
const store = new Map<string, string>();
Object.assign(globalThis, {
  window: {
    localStorage: {
      getItem: (k: string) => store.get(k) ?? null,
      setItem: (k: string, v: string) => store.set(k, v),
      removeItem: (k: string) => store.delete(k),
    },
  },
});
const saved = () => JSON.parse(store.get(KEY) ?? "[]").sort();

beforeEach(() => setMySkills(["SQL", "Python", "Figma"]));

test("edits made while a resume is being read are kept", () => {
  const add = skillAdder(); // the read starts
  setMySkills(["SQL", "Python", "Rust"]); // Figma removed, Rust added
  assert.equal(add(["Git"]), true);
  assert.deepEqual(saved(), ["Git", "Python", "Rust", "SQL"]);
});

test("Clear cancels a resume that is still being read", () => {
  const add = skillAdder();
  clearMySkills();
  assert.equal(add(["Git"]), false);
  assert.equal(store.has(KEY), false);
  assert.equal(skillAdder()(["Git"]), true); // a new read works
  assert.deepEqual(saved(), ["Git"]);
});
