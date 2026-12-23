"use client";

import Link from "next/link";
import { useMemo, useRef, useState } from "react";
import { bestMatches, trackGaps, type FitPosting } from "@/lib/fit";
import { TRACKS } from "@/lib/format";
import { clearMySkills, matchSkills, setMySkills, skillAdder, SKILL_NAMES, useMySkills } from "@/lib/mySkills";
import { readPdf, RESUME_MESSAGES, ResumeError } from "@/lib/resume";
import { resumeSkills } from "@/lib/skills";
import { Cross } from "./Icons";
import { MatchLists } from "./MatchLists";

const button =
  "min-h-12 bg-fg px-6 font-display font-extrabold text-bg transition-colors hover:bg-go hover:text-go-fg disabled:opacity-60 disabled:hover:bg-fg disabled:hover:text-bg";
const field = "block w-full border-[1.5px] border-border bg-bg text-base transition-colors hover:border-fg";
const plural = (n: number, one: string, many = `${one}s`) => (n === 1 ? one : many);

export function FitChecker({ postings }: { postings: FitPosting[] }) {
  const mine = useMySkills();
  const [status, setStatus] = useState(""); // what the last resume gave us
  return (
    <>
      <div className="grid items-start gap-8 lg:grid-cols-2">
        <ResumeInput status={status} setStatus={setStatus} />
        <SkillList mine={mine} onClear={() => setStatus("")} />
      </div>
      {mine.length > 0 && <Results postings={postings} mine={mine} />}
      <Limits postings={postings} />
    </>
  );
}

function ResumeInput({ status, setStatus }: { status: string; setStatus: (status: string) => void }) {
  const [pasted, setPasted] = useState("");
  const [reading, setReading] = useState(false);
  const [error, setError] = useState("");

  function addFrom(text: string, add = skillAdder()) {
    const found = resumeSkills(text, matchSkills, SKILL_NAMES);
    if (!add(found)) return setStatus(""); // cleared while we were reading
    setStatus(
      found.length
        ? `We found ${found.length} ${plural(found.length, "skill")} in your resume. Check the list and fix anything we got wrong.`
        : "We didn’t find any skills from our list. Add them below.",
    );
  }

  async function pickFile(input: HTMLInputElement) {
    const file = input.files?.[0];
    if (!file) return;
    setError("");
    setStatus("Reading your resume…");
    setReading(true);
    const add = skillAdder();
    try {
      addFrom(await readPdf(file), add);
    } catch (e) {
      setStatus("");
      setError(e instanceof ResumeError ? e.message : RESUME_MESSAGES.unreadable);
    } finally {
      input.value = ""; // the file isn't kept, and the same one can be picked again
      setReading(false);
      // Disabling the picker dropped its focus; give it back unless the student has moved on.
      requestAnimationFrame(() => {
        if (document.activeElement === document.body) input.focus();
      });
    }
  }

  return (
    <section aria-labelledby="resume" className="border-2 border-fg bg-surface p-5 md:p-6">
      <h2 id="resume" className="text-xl font-black">
        Start from your resume
      </h2>
      <label className="mt-4 block">
        <span className="block font-bold">Upload a PDF</span>
        <input
          type="file"
          accept=".pdf,application/pdf"
          disabled={reading}
          onChange={(e) => void pickFile(e.currentTarget)}
          className={`${field} mt-1 p-1.5 file:mr-3 file:min-h-11 file:border-0 file:bg-fg file:px-5 file:font-display file:font-extrabold file:text-bg disabled:opacity-60`}
        />
      </label>
      <form
        className="mt-5"
        onSubmit={(e) => {
          e.preventDefault();
          if (!pasted.trim()) return;
          setError("");
          addFrom(pasted);
          setPasted("");
        }}
      >
        <label className="block">
          <span className="block font-bold">Or paste its text</span>
          {/* Spell checkers can send what you type to a server, so they are off here. */}
          <textarea
            value={pasted}
            onChange={(e) => setPasted(e.target.value)}
            rows={5}
            autoComplete="off"
            spellCheck={false}
            data-gramm="false"
            className={`${field} mt-1 px-3 py-2 caret-go`}
          />
        </label>
        <button type="submit" disabled={reading} className={`${button} mt-3`}>
          Find my skills
        </button>
      </form>
      <p role="status" className={status ? "mt-4 font-bold" : ""}>
        {status}
      </p>
      {error && (
        <p role="alert" className="mt-4 font-bold text-warning">
          {error}
        </p>
      )}
    </section>
  );
}

function SkillList({ mine, onClear }: { mine: string[]; onClear: () => void }) {
  const [choice, setChoice] = useState("");
  const list = useRef<HTMLUListElement>(null);
  const select = useRef<HTMLSelectElement>(null);

  function remove(name: string) {
    const at = mine.indexOf(name);
    setMySkills(mine.filter((s) => s !== name));
    // The pressed button is gone, so move focus to the one that took its place, or to the picker.
    requestAnimationFrame(() => (list.current?.querySelectorAll("button")[at] ?? select.current)?.focus());
  }

  return (
    <section aria-labelledby="my-skills">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4">
        <h2 id="my-skills" className="text-xl font-black">
          Your skills
          {mine.length > 0 && <span className="figures ml-2 text-muted">{mine.length}</span>}
        </h2>
        {mine.length > 0 && (
          <button
            type="button"
            onClick={() => {
              clearMySkills();
              onClear();
              select.current?.focus();
            }}
            className="min-h-11 text-sm font-bold text-link underline"
          >
            Clear<span className="sr-only"> all skills</span>
          </button>
        )}
      </div>
      {mine.length > 0 ? (
        <ul ref={list} className="mt-2 flex flex-wrap gap-2">
          {mine.map((name) => (
            <li key={name} className="inline-flex min-h-10 items-center border-[1.5px] border-border bg-surface pl-3 text-sm font-bold">
              {name}
              <button
                type="button"
                onClick={() => remove(name)}
                aria-label={`Remove ${name}`}
                className="grid min-h-10 min-w-10 place-items-center text-muted transition-colors hover:text-fg"
              >
                <Cross />
              </button>
            </li>
          ))}
        </ul>
      ) : (
        <p className="mt-2 border-2 border-dashed border-border px-5 py-6 text-muted">
          None yet. Start from your resume, or add skills one at a time.
        </p>
      )}
      <form
        className="mt-4 flex items-end gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          if (choice) setMySkills([...mine, choice]);
          setChoice("");
          select.current?.focus();
        }}
      >
        <label className="block min-w-0 flex-1 text-sm font-bold">
          Add a skill
          <select ref={select} value={choice} onChange={(e) => setChoice(e.target.value)} className={`${field} mt-1 min-h-12 bg-surface px-2`}>
            <option value="">Choose…</option>
            {SKILL_NAMES.filter((s) => !mine.includes(s))
              .sort((a, b) => a.localeCompare(b))
              .map((s) => (
                <option key={s}>{s}</option>
              ))}
          </select>
        </label>
        <button type="submit" className={button}>
          Add
        </button>
      </form>
      <p className="mt-4 max-w-[58ch] text-sm text-muted">
        Read on this device. Your resume is never uploaded. We keep only this list, in your browser.
      </p>
    </section>
  );
}

function Results({ postings, mine }: { postings: FitPosting[]; mine: string[] }) {
  const tracks = useMemo(() => {
    const readable = (key: string) => postings.filter((p) => p.track === key && p.skills).length;
    return Object.keys(TRACKS)
      .filter((key) => postings.some((p) => p.track === key))
      .sort((a, b) => readable(b) - readable(a));
  }, [postings]);
  const [picked, setPicked] = useState<string | null>(null);
  const track = picked ?? tracks[0];
  const matches = useMemo(() => bestMatches(postings, mine), [postings, mine]);
  if (!track) return null;
  const { readable, gaps } = trackGaps(postings, track, mine);

  return (
    <div className="mt-12 grid items-start gap-x-10 gap-y-12 lg:grid-cols-[24rem_minmax(0,1fr)]">
      <section aria-labelledby="gaps">
        <label className="block text-sm font-bold">
          Field
          <select value={track} onChange={(e) => setPicked(e.target.value)} className={`${field} mt-1 min-h-12 bg-surface px-2`}>
            {tracks.map((key) => (
              <option key={key} value={key}>
                {TRACKS[key]}
              </option>
            ))}
          </select>
        </label>
        <h2 id="gaps" className="mt-5 text-xl font-black">
          {TRACKS[track]}
          <span className="mx-1.5 font-sans">·</span>
          <span className="figures">{readable}</span> {plural(readable, "posting")} we could read
        </h2>
        {gaps === null ? (
          <p className="mt-3 border-2 border-dashed border-border px-5 py-6 text-muted">
            {readable === 0
              ? "We couldn’t read any of these postings, so there are no skills to rank."
              : `We could read only ${readable} of these postings, too few to rank skills.`}
          </p>
        ) : gaps.length === 0 ? (
          <p className="mt-3 border-2 border-dashed border-border px-5 py-6 text-muted">
            You list every skill these postings name.
          </p>
        ) : (
          <table className="mt-3 w-full border border-border bg-surface">
            <thead>
              <tr className="plate-type bg-ink-bar text-left text-xs text-ink-bar-fg">
                <th scope="col" className="px-4 py-2.5">
                  You don&rsquo;t list yet
                </th>
                <th scope="col" className="px-4 py-2.5 text-right">
                  Named in
                </th>
              </tr>
            </thead>
            <tbody>
              {gaps.map(({ skill, n }) => (
                <tr key={skill} className="border-t border-border">
                  <th scope="row" className="px-4 py-3 text-left font-bold">
                    {skill}
                  </th>
                  <td className="figures whitespace-nowrap px-4 py-3 text-right font-bold">
                    {n} of {readable}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      <section aria-labelledby="matches">
        <h2 id="matches" className="text-xl font-black">
          Best matches
        </h2>
        <p className="mt-1 text-muted">From every field, by the share of a posting&rsquo;s skills you list.</p>
        {matches.length === 0 ? (
          <p className="mt-3 border-2 border-dashed border-border px-5 py-6 text-muted">
            No open posting we could read names a skill you list.
          </p>
        ) : (
          <ol className="mt-3 border border-border border-t-2 border-t-fg bg-surface">
            {matches.map(({ posting: p, match }) => (
              <li key={p.id} className="border-b border-border px-4 py-3.5 last:border-b-0 md:px-5">
                <div className="grid grid-cols-[minmax(0,1fr)_auto] items-baseline gap-x-4">
                  <h3 className="break-words font-sans font-bold leading-snug">
                    {/* No prefetch: loading the matches early would tell the server which postings matched. */}
                    <Link href={`/jobs/${p.id}/`} prefetch={false} className="hover:text-link hover:underline">
                      {p.title}
                    </Link>
                  </h3>
                  <p className="figures font-extrabold">
                    {match.have.length} of {match.have.length + match.missing.length} skills
                  </p>
                </div>
                <p className="text-sm text-muted">{[p.employer, p.terms.join(" / ")].filter(Boolean).join(" · ")}</p>
                <MatchLists match={match} />
              </li>
            ))}
          </ol>
        )}
      </section>
    </div>
  );
}

function Limits({ postings }: { postings: FitPosting[] }) {
  const readable = postings.filter((p) => p.skills).length;
  return (
    <p className="mt-12 max-w-[68ch] border-t border-border pt-4 text-sm text-muted">
      We could read <span className="figures">{readable}</span> of <span className="figures">{postings.length}</span> open
      postings. A posting that says &ldquo;Python or Java&rdquo; names both, so a missing skill isn&rsquo;t always
      required. Skills are found with simple rules from a list of <span className="figures">{SKILL_NAMES.length}</span> and
      can be missed.
    </p>
  );
}
