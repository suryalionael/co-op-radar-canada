// Reads the text of a PDF resume on the student's own device. Nothing here sends anything anywhere, and
// the PDF reader (pdf.js, served from this site) is downloaded only when a file is picked.

export type ResumeProblem = "not_pdf" | "too_big" | "too_long" | "locked" | "scanned" | "unreadable";

export const RESUME_MESSAGES: Record<ResumeProblem, string> = {
  not_pdf: "That isn't a PDF. Save your resume as a PDF, or paste its text.",
  too_big: "That file is over 5 MB. Try a smaller PDF, or paste your resume's text.",
  too_long: "That PDF has more than 10 pages. Paste the text you want us to read.",
  locked: "That PDF has a password. Save a copy without one, or paste your resume's text.",
  scanned: "We couldn't find text in that PDF. It may be a scan. Paste your resume's text instead.",
  unreadable: "We couldn't read that PDF. Paste your resume's text instead.",
};

const MAX_BYTES = 5 * 1024 * 1024;
const MAX_PAGES = 10;
const MIN_CHARS = 50; // fewer than this on the whole resume means the pages are pictures

export class ResumeError extends Error {
  problem: ResumeProblem;

  constructor(problem: ResumeProblem) {
    super(RESUME_MESSAGES[problem]);
    this.name = "ResumeError";
    this.problem = problem;
  }
}

/** What went wrong inside pdf.js. */
export function problemOf(error: unknown): ResumeProblem {
  return (error as { name?: unknown } | null)?.name === "PasswordException" ? "locked" : "unreadable";
}

// The legacy build supports older browsers.
const loadPdfjs = () => import("pdfjs-dist/legacy/build/pdf.mjs");

export async function readPdfBytes(data: Uint8Array): Promise<string> {
  if (data.length > MAX_BYTES) throw new ResumeError("too_big");
  if (!new TextDecoder("latin1").decode(data.subarray(0, 1024)).includes("%PDF-")) throw new ResumeError("not_pdf");
  try {
    const { getDocument, VerbosityLevel } = await loadPdfjs();
    const task = getDocument({ data, verbosity: VerbosityLevel.ERRORS });
    try {
      const pdf = await task.promise;
      if (pdf.numPages > MAX_PAGES) throw new ResumeError("too_long");
      const pages: string[] = [];
      for (let n = 1; n <= pdf.numPages; n++) {
        const { items } = await (await pdf.getPage(n)).getTextContent();
        pages.push(items.map((item) => ("str" in item ? item.str + (item.hasEOL ? "\n" : "") : "")).join(""));
      }
      const text = pages.join("\n");
      if (text.replace(/\s/g, "").length < MIN_CHARS) throw new ResumeError("scanned");
      return text;
    } finally {
      await task.destroy();
    }
  } catch (error) {
    throw error instanceof ResumeError ? error : new ResumeError(problemOf(error));
  }
}

export async function readPdf(file: File): Promise<string> {
  if (file.size > MAX_BYTES) throw new ResumeError("too_big");
  const data = new Uint8Array(await file.arrayBuffer());
  try {
    const { GlobalWorkerOptions } = await loadPdfjs();
    GlobalWorkerOptions.workerSrc = new URL("pdfjs-dist/legacy/build/pdf.worker.min.mjs", import.meta.url).toString();
  } catch {
    throw new ResumeError("unreadable"); // the reader didn't download
  }
  return readPdfBytes(data);
}
