import assert from "node:assert/strict";
import test from "node:test";
import { problemOf, readPdf, readPdfBytes, ResumeError, type ResumeProblem } from "../lib/resume.ts";
import { makePdf } from "./makePdf.ts";

const problem = (p: ResumeProblem) => (e: unknown) => e instanceof ResumeError && e.problem === p;
const bytes = (s: string) => new TextEncoder().encode(s);
const long = "Python developer with SQL and Git experience at Acme Corporation";

test("text keeps its line breaks", async () => {
  assert.match(await readPdfBytes(makePdf([[long, "R, Tableau"]])), /Corporation\s*\n\s*R, Tableau/);
});

test("pages are read in order, on separate lines", async () => {
  assert.match(await readPdfBytes(makePdf([[long], ["Second page"]])), /Corporation\s*\n\s*Second page/);
});

test("a file that isn't a PDF is named", () => assert.rejects(readPdfBytes(bytes("PK not a pdf")), problem("not_pdf")));

test("a file over 5 MB is refused before it is read", async () => {
  await assert.rejects(readPdfBytes(new Uint8Array(5 * 1024 * 1024 + 1)), problem("too_big"));
  const file = { size: 5 * 1024 * 1024 + 1, arrayBuffer: () => assert.fail("read the file") } as unknown as File;
  await assert.rejects(readPdf(file), problem("too_big"));
});

test("a PDF without text is a scan", () => assert.rejects(readPdfBytes(makePdf([[]])), problem("scanned")));

test("10 pages are fine, 11 are too long", async () => {
  const pages = (n: number) => makePdf(Array.from({ length: n }, () => [long]));
  await readPdfBytes(pages(10));
  await assert.rejects(readPdfBytes(pages(11)), problem("too_long"));
});

test("a damaged PDF is unreadable", () =>
  assert.rejects(readPdfBytes(bytes("%PDF-1.7\nbroken")), problem("unreadable")));

test("a locked PDF is named", () => {
  assert.equal(problemOf({ name: "PasswordException" }), "locked");
  assert.equal(problemOf(new Error("anything else")), "unreadable");
});
