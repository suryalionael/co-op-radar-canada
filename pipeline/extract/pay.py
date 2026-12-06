"""Stated pay.

Ontario (since 2026) and British Columbia (since 2023) require public job postings to state the
expected pay or its range, so many Canadian postings now carry a line like "$34–$36/hour CAD".
This extractor reads that line and nothing else: no estimates, no pay from other postings.

Rules, strict on purpose (a wrong wage is worse than "not stated"):

- An amount or a range of amounts, in dollars, with a period stated next to it ("per hour",
  "/hr", "annually") or earlier in the same sentence ("hourly pay range", "annual salary").
- A range stated only in US dollars is dropped: it is not what the job pays in Canada. When a
  posting gives a US range and a Canada range, the Canada range is kept.
- An amount outside a plausible band for its period (see PLAUSIBLE) is dropped; it is probably a
  budget, a bonus or a funding round.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

PLAUSIBLE = {"hour": (12, 150), "week": (500, 6000), "month": (2000, 25000), "year": (25000, 300000)}

_CUR = r"(?:CAD|CDN|USD)"
_NUM = r"\d{1,3}(?:,\d{3})+|\d+(?:\.\d{1,2})?"
_UNIT = r"(?:\s*/\s*h(?:ou)?r\b|\s+per\s+hour)?"  # "$24/hr - $70/hr": the period may sit between the two
_RANGE = re.compile(
    rf"(?:{_CUR}\s*)?(?:CA|C|US)?\$\s?(?P<a>{_NUM})\s?(?P<ak>[kK])?(?:\s*{_CUR})?"
    rf"(?:{_UNIT}\s*(?:-|–|—|to)\s*(?:{_CUR}\s*)?(?:CA|C|US)?\$?\s?(?P<b>{_NUM})\s?(?P<bk>[kK])?)?"
)
_PERIODS = [
    ("hour", re.compile(r"per\s+hour|/\s*h(?:ou)?r\b|an\s+hour|hourly|/\s*h\b|de l'heure", re.I)),
    ("week", re.compile(r"per\s+week|/\s*w(?:ee)?k\b|weekly", re.I)),
    ("month", re.compile(r"per\s+month|/\s*mo(?:nth)?\b|monthly", re.I)),
    ("year", re.compile(r"per\s+(?:year|annum)|/\s*y(?:ea)?r\b|annual(?:ly)?|a\s+year|salary", re.I)),
]
_CAD = re.compile(r"\b(?:CAD|CDN)\b|C\$|CA\$|Canadian dollars|Canada", re.I)
_USD = re.compile(r"\bUSD\b|US\$|\bUS\b|U\.S\.|United States", re.I)
AFTER = 40
_SENTENCE_END = re.compile(r"\.\s+(?=[A-Z])")  # "i.e. “CDN”" is not the end of a sentence


@dataclass(frozen=True)
class Pay:
    min: float
    max: float
    period: str  # hour, week, month or year
    currency: str | None  # "CAD" when stated; None when the posting gives only "$"
    evidence: str  # the posting's exact words


def _number(digits: str, k: str | None) -> float:
    value = float(digits.replace(",", ""))
    return value * 1000 if k else value


def _sentence_start(text: str, at: int) -> int:
    """Start of the sentence holding `at`. A short line just above counts as part of it: Greenhouse
    prints pay as a heading ("Hourly Rate") over the amounts."""
    line = text.rfind("\n", 0, at)
    if line >= 0:
        above = text.rfind("\n", 0, line)
        if line - above <= 40:
            line = above
    cut = max(text.rfind(". ", 0, at), line)
    return cut + 1 if cut >= 0 else 0


def _period(after: str, before: str) -> str | None:
    for name, pattern in _PERIODS:  # stated right after the amount
        if pattern.search(after):
            return name
    for name, pattern in _PERIODS:  # or earlier in the sentence ("the hourly range is ...")
        if pattern.search(before):
            return name
    return None


def extract_pay(text: str) -> Pay | None:
    found: list[Pay] = []
    for m in _RANGE.finditer(text or ""):
        low = _number(m["a"], m["ak"])
        high = _number(m["b"], m["bk"] or m["ak"]) if m["b"] else low
        if high < low:
            continue
        after = _SENTENCE_END.split(text[m.end() : m.end() + AFTER])[0]
        before = text[_sentence_start(text, m.start()) : m.start()]
        period = _period(after, before[-80:])
        if period is None:
            continue
        lo_ok, hi_ok = PLAUSIBLE[period]
        if not (lo_ok <= low and high <= hi_ok):
            continue
        # Currency: the words of the amount itself and just after it, then the clause before it.
        near = m.group(0) + after[:25]
        clause = before[-45:]
        if _USD.search(near) or (not _CAD.search(near) and _USD.search(clause)):
            continue
        currency = "CAD" if _CAD.search(near) or _CAD.search(clause) else None
        span_end = m.end()
        tail = re.match(r"[^.\n]{0,25}?(?:per\s+\w+|/\s*\w+|hourly|annually)(?:\s*\(?(?:CAD|CDN)\)?)?", after)
        if tail:
            span_end += tail.end()
        found.append(Pay(low, high, period, currency, text[m.start() : span_end].strip()))
    if not found:
        return None
    return next((p for p in found if p.currency == "CAD"), found[0])
