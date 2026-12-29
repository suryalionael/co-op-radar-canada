import type { Match } from "@/lib/fit";

/** The skills a posting names, split into the ones the student lists and the ones they don't. */
export function MatchLists({ match }: { match: Match }) {
  return (
    <dl className="mt-2 grid grid-cols-[auto_minmax(0,1fr)] gap-x-3 gap-y-1 text-[0.9375rem]">
      {match.have.length > 0 && (
        <>
          <dt className="plate-type pt-0.5 text-xs text-go">Have</dt>
          <dd>{match.have.join(", ")}</dd>
        </>
      )}
      {match.missing.length > 0 && (
        <>
          <dt className="plate-type pt-0.5 text-xs text-muted">Missing</dt>
          <dd className="text-muted">{match.missing.join(", ")}</dd>
        </>
      )}
    </dl>
  );
}
