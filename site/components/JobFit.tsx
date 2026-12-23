"use client";

import Link from "next/link";
import { matchPosting, MIN_SKILLS } from "@/lib/fit";
import { useMySkills } from "@/lib/mySkills";
import { MatchLists } from "./MatchLists";

/** How the skills a posting names compare with the ones the student lists in this browser. */
export function JobFit({ skills }: { skills: string[] | null }) {
  const mine = useMySkills();
  const named = skills?.length ?? 0;
  if (mine.length === 0 && named < MIN_SKILLS) return null;
  const match = matchPosting(skills, mine);
  const link = "inline-flex min-h-11 items-center font-bold text-link underline";

  return (
    <section aria-labelledby="my-fit" className="mt-6 border-[1.5px] border-border bg-surface p-5">
      <h2 id="my-fit" className="text-lg font-black">
        My fit
      </h2>
      {mine.length === 0 ? (
        <p className="mt-1">
          This posting names <span className="figures font-bold">{named}</span> skills we track.{" "}
          <Link href="/fit/" className={link}>
            Check my fit
          </Link>
        </p>
      ) : (
        <>
          {match ? (
            <>
              <p className="mt-1 font-bold">
                You list <span className="figures">{match.have.length}</span> of the <span className="figures">{named}</span>{" "}
                skills this posting names.
              </p>
              <MatchLists match={match} />
            </>
          ) : (
            <p className="mt-1 text-muted">Not enough skill detail to compare.</p>
          )}
          <Link href="/fit/" className={`${link} mt-1`}>
            Edit my skills
          </Link>
        </>
      )}
    </section>
  );
}
