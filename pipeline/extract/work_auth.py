"""Who may apply: a citizens-only rule, a security clearance, no visa sponsorship, or export rules.

International students on study permits are a large share of co-op students, and a posting that
only Canadian citizens may take wastes their application. This extractor finds the sentence that
says so and keeps it as evidence. It is strict: equal-opportunity lines that list "citizenship" as
a protected ground, and lines about US work authorization, are not requirements for a Canadian job.

Kinds, strongest first (the first one found wins):

- citizen_pr: only Canadian citizens (and sometimes permanent residents) may apply.
- clearance: the job needs a government security clearance or Reliability Status.
- no_sponsorship: the employer won't sponsor a visa or work permit. Co-op students usually work
  on a co-op work permit, so this is a label, not a reason to hide the posting.
- export_control: an offer may depend on citizenship under export-control laws.
"""

from __future__ import annotations

import re

KINDS = ("citizen_pr", "clearance", "no_sponsorship", "export_control")

_PATTERNS: dict[str, re.Pattern[str]] = {
    "citizen_pr": re.compile(
        r"(?:must|required to|need to|should)\s+(?:be|hold)\s+(?:an?\s+)?canadian\s+citizen"
        r"|(?:open|available|restricted|limited)\s+(?:only\s+)?to\s+canadian\s+citizens"
        r"|canadian\s+citizens?(?:hip)?\s*(?:and|or|/)\s*permanent\s+residen\w*\s+(?:only|are\s+eligible)"
        r"|canadian\s+citizenship\s+(?:is\s+)?required"
        r"|citoyen(?:ne)?s?\s+canadien(?:ne)?s?\s+(?:ou\s+r[ée]sident\w*\s+permanent\w*\s+)?seulement",
        re.I,
    ),
    "clearance": re.compile(
        r"reliability\s+status|(?:security|secret|top\s+secret|government)\s+clearance"
        r"|(?:secret|security)\s+(?:level\s+)?(?:clearance|screening)\s+(?:is\s+)?required"
        r"|cote\s+de\s+fiabilit[ée]|habilitation\s+de\s+s[ée]curit[ée]",
        re.I,
    ),
    "no_sponsorship": re.compile(
        r"(?:visa|work\s+permit|immigration)\s+(?:sponsorship|support)(?:\s+or\s+support)?\s+(?:is\s+|are\s+)?"
        r"(?:not\s+(?:available|offered|provided)|unavailable)"
        r"|(?:unable|not\s+able|cannot|can't|will\s+not|won't|do\s+not|does\s+not)\s+(?:to\s+)?"
        r"(?:provide|offer|support|sponsor)\s+(?:visa\s+|work\s+permit\s+|immigration\s+)?(?:sponsorship|visas?|work\s+permits?)"
        r"|without\s+(?:the\s+need\s+for\s+)?(?:visa\s+)?sponsorship",
        re.I,
    ),
    "export_control": re.compile(
        r"(?:offer|employment)\s+(?:may|might|will)\s+be\s+contingent\s+(?:up)?on\s+(?:your\s+)?citizenship"
        r"|export[- ]control\w*[^.]{0,80}citizenship|citizenship[^.]{0,80}export[- ]control",
        re.I,
    ),
}
_US_ONLY = re.compile(r"United States|\bU\.S\.|\bUS\b|H-1B|green card", re.I)
_SENTENCES = re.compile(r"(?<=[.!?])\s+(?=[A-Z\"“])|\n+")


def extract_work_auth(text: str) -> tuple[str | None, str | None]:
    """(kind, the sentence that says it), or (None, None)."""
    sentences = [s.strip() for s in _SENTENCES.split(text or "") if s.strip()]
    for kind in KINDS:
        for sentence in sentences:
            if not _PATTERNS[kind].search(sentence):
                continue
            if kind == "no_sponsorship" and _US_ONLY.search(sentence):
                continue  # a US work-authorization line says nothing about a Canadian job
            return kind, sentence
    return None, None
