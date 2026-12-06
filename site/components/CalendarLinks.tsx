import { ArrowUpRight } from "./Icons";

// The feeds are static files written by pipeline/calendar_feed.py into public/calendar/.
const HOST = (process.env.NEXT_PUBLIC_SITE_URL ?? "https://co-op-radar-canada.vercel.app").replace(/^https?:\/\//, "");

/** Subscribe links for one calendar feed: the calendar app keeps it up to date as the data changes. */
export function CalendarLinks({ feed, what }: { feed: "hiring-windows" | "programs"; what: string }) {
  const webcal = `webcal://${HOST}/calendar/${feed}.ics`;
  const link = "inline-flex min-h-11 items-center font-bold text-link underline";
  return (
    <section aria-label="Calendar feed" className="mt-6 max-w-[62ch] border-[1.5px] border-border bg-surface px-4 py-3 text-sm">
      <p>
        <strong className="font-bold">Put {what} in your calendar.</strong>{" "}
        <span className="text-muted">It updates on its own as we learn more.</span>
      </p>
      <p className="mt-1 flex flex-wrap gap-x-5">
        <a
          href={`https://calendar.google.com/calendar/r?cid=${encodeURIComponent(webcal)}`}
          target="_blank"
          rel="noopener noreferrer"
          className={link}
        >
          Google Calendar&nbsp;
          <ArrowUpRight />
        </a>
        <a href={webcal} className={link}>
          Apple or Outlook
        </a>
        <a href={`/calendar/${feed}.ics`} download className={link}>
          Download .ics
        </a>
      </p>
    </section>
  );
}
