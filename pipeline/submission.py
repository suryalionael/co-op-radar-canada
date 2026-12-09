"""Check a "Submit a posting" issue (.github/ISSUE_TEMPLATE/submit-posting.yml) before a person reviews it.

Run by .github/workflows/submission.yml on every new or edited submission issue:

    ISSUE_BODY=... python -m pipeline.submission <comment.md>

Writes the comment to post and prints "ready" or "needs-changes". A crash exits non-zero, so it shows as a failed run.
Stdlib only, so the workflow needs no install. The issue body is untrusted text: it is only parsed here,
never run or put into a shell.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent
POSTINGS = ROOT / "site" / "public" / "data" / "postings.json"
NO_RESPONSE = "_No response_"
# CLAUDE.md: never these sources. Matched on the host and every subdomain.
BLOCKED_HOSTS = ("linkedin.com", "lnkd.in", "indeed.com", "glassdoor.com", "glassdoor.ca", "reddit.com", "redd.it")
REQUIRED = ("Employer", "Job title", "Posting URL", "Location", "Province or territory", "Term", "Duration")
MARKER = "<!-- co-op-radar-submission-check -->"


def parse_form(body: str) -> dict[str, str]:
    """'### Label\\n\\nvalue' sections of an issue-form body; an empty answer reads as ''."""
    fields: dict[str, str] = {}
    for section in re.split(r"^### ", body.replace("\r\n", "\n"), flags=re.MULTILINE)[1:]:
        label, _, value = section.partition("\n")
        value = value.strip()
        fields[label.strip()] = "" if value == NO_RESPONSE else value
    return fields


def blocked(host: str) -> bool:
    return any(host == h or host.endswith("." + h) for h in BLOCKED_HOSTS)


def normalise_url(url: str) -> str:
    parts = urlsplit(url.strip())
    return f"{parts.netloc.lower().removeprefix('www.')}{parts.path.rstrip('/')}"


def check(fields: dict[str, str], known_urls: set[str], today: dt.date) -> tuple[list[str], list[str]]:
    """(problems that must be fixed, notes for the reviewer)."""
    problems: list[str] = []
    notes: list[str] = []
    for label in REQUIRED:
        if not fields.get(label):
            problems.append(f"**{label}** is empty.")

    url = fields.get("Posting URL", "")
    if url:
        parts = urlsplit(url)
        host = (parts.hostname or "").lower()
        if parts.scheme != "https" or not host or " " in url:
            problems.append("**Posting URL** must be a single link starting with `https://`.")
        elif blocked(host):
            problems.append(
                f"**Posting URL** points to `{host}`. We can only use the employer's own posting "
                "(their career site or job board), not LinkedIn, Indeed, Glassdoor or Reddit."
            )
        elif normalise_url(url) in known_urls:
            problems.append("This posting is already on Co-op Radar, so there's nothing to add.")

    deadline = fields.get("Application deadline", "")
    if deadline:
        try:
            day = dt.date.fromisoformat(deadline)
        except ValueError:
            problems.append("**Application deadline** must be written as YYYY-MM-DD, for example 2026-12-15.")
        else:
            if day < today:
                problems.append(f"**Application deadline** ({deadline}) has already passed.")

    others = [label for label in ("Term", "Duration", "Where did this information come from?")
              if "Other" in fields.get(label, "")]  # fmt: skip
    if others and not fields.get("Anything else?"):
        problems.append(f"You chose **Other** for {', '.join(others)}: explain it under **Anything else?**")

    if fields.get("Before you submit", "").count("[X]") + fields.get("Before you submit", "").count("[x]") < 2:
        problems.append("Tick both boxes under **Before you submit**.")

    if not fields.get("Words from the posting") and not all(
        "Not stated" in fields.get(label, "Not stated") for label in ("Term", "Duration")
    ):
        notes.append("No quote from the posting: the reviewer will read the term and length from the link.")
    return problems, notes


def comment(problems: list[str], notes: list[str]) -> str:
    if problems:
        head = "Thanks for the submission. A few things need fixing before someone can review it:"
        tail = "Edit the issue to fix them, and this check runs again on its own."
        lines = [MARKER, head, "", *[f"- {p}" for p in problems], "", tail]
    else:
        lines = [MARKER, "Thanks! The submission passed the automatic checks and is waiting for a person to review it."]
    if notes:
        lines += ["", *[f"- {n}" for n in notes]]
    return "\n".join(lines) + "\n"


def known_urls(path: Path = POSTINGS) -> set[str]:
    if not path.exists():
        return set()
    return {normalise_url(p["url"]) for p in json.loads(path.read_text(encoding="utf-8"))}


def main(argv: list[str]) -> int:
    problems, notes = check(parse_form(os.environ.get("ISSUE_BODY", "")), known_urls(), dt.date.today())
    Path(argv[1]).write_text(comment(problems, notes), encoding="utf-8")
    print("needs-changes" if problems else "ready")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
