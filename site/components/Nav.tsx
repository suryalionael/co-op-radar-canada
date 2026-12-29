"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { alertsEnabled } from "@/lib/alerts";
import { useSaved } from "@/lib/saved";

const LINKS = [
  { href: "/", label: "Jobs" },
  { href: "/companies/", label: "Companies" },
  { href: "/programs/", label: "Programs" },
  { href: "/season/", label: "Season" },
  { href: "/saved/", label: "Saved" },
  { href: "/fit/", label: "My fit" },
  ...(alertsEnabled ? [{ href: "/alerts/", label: "Alerts" }] : []),
  { href: "/about/", label: "About" },
];

export function Nav() {
  const pathname = usePathname();
  const savedCount = Object.keys(useSaved()).length;
  return (
    <nav aria-label="Main" className="-mx-4 min-w-0 max-w-[calc(100%+2rem)] overflow-x-auto px-4 md:mx-0 md:max-w-full md:px-0">
      <ul className="flex gap-1 whitespace-nowrap md:gap-4">
        {LINKS.map(({ href, label }) => {
          const current = href === "/" ? pathname === "/" : pathname.startsWith(href.replace(/\/$/, ""));
          return (
            <li key={href}>
              <Link
                href={href}
                aria-current={current ? "page" : undefined}
                className={`inline-flex min-h-11 items-center border-b-[3px] px-1.5 pt-0.5 font-display text-base font-bold transition-colors md:text-[1.0625rem] ${
                  current ? "border-signal text-rail-fg" : "border-transparent text-rail-muted hover:text-rail-fg"
                }`}
              >
                {label}
                {href === "/saved/" && savedCount > 0 && (
                  <span className="figures ml-1.5 bg-signal px-1.5 text-sm font-extrabold leading-5 text-signal-fg">
                    <span className="sr-only">(</span>
                    {savedCount}
                    <span className="sr-only">)</span>
                  </span>
                )}
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}
