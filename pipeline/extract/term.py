"""Work-term extractor: which term a posting is for, and its dates when stated.

Finds, in the title first and then the description:

- a season and year: "Summer 2027", "Fall term 2026", "Winter '27", "2027 Summer",
  "été 2027"
- two seasons sharing one year: "Summer/Fall 2027", "Fall/Winter 2026". The year
  belongs to the first season; a later season that comes earlier in the calendar
  year is the next year's, so "Fall/Winter 2026" is Fall 2026 and Winter 2027 (an
  8-month term starting in September), never Winter 2026.
- a month range: "May–August 2027", "January to April 2027",
  "September 2026 - April 2027"
- a start month: "May 2027 start", "starting January 2027", "start date: May 2027"
- a month and year on their own: "May 2027 GIS Co-op", "(Winter/January 2027)",
  "Jan 2027". In the title this always counts. In the description it counts only
  when the same sentence names the work term (co-op, internship, term, start...)
  and no deadline word comes right before it ("apply by May 2027" is not a term).

Canadian co-op terms follow the school calendar: Winter is January to April,
Summer is May to August, Fall is September to December. A month range or start
month is named after the term its first month falls in.

"Spring" means different months at different schools (May to August at some,
a shorter April to June term at others), so "Spring 2027" is never mapped to a
term. It is reported as `ambiguous` with its evidence kept.

Dates about the student's graduation are not work terms: "with a graduation date
between December 2027 and Summer 2028" or "you will graduate in fall 2027" add no
term. Any date with a graduation word shortly before it in the same sentence is
skipped.

A season with no year ("Summer Co-op", "Intern (Summer)", "Winter Session") is
used only when nothing above matched, and from the description only when it names
one season (several are a program blurb, not this role's term). It becomes the next
term of that season after a reference date (the day the posting was last seen open),
or that season of a bare year the title gives ("Intern (Summer) - 2027"). Its status
is `inferred`, never `stated`. Without a reference date nothing is inferred.

A bare year with no season ("Intern 2027", "(2027)") names no term, so it adds none;
it is kept as `year`.

Years before MIN_TERM_YEAR are ignored everywhere ("since Summer 2024" in a company
blurb is not a work term). A term that ended before the posting was published is
otherwise kept exactly as stated; `term_in_past` flags it.
"""

from __future__ import annotations

import calendar
import datetime as dt
import re
from dataclasses import dataclass, field

SEASONS = {
    "winter": "Winter",
    "hiver": "Winter",
    "spring": "Spring",
    "printemps": "Spring",
    "summer": "Summer",
    "été": "Summer",
    "ete": "Summer",
    "fall": "Fall",
    "autumn": "Fall",
    "automne": "Fall",
}
MONTHS = {name.lower(): i for i, name in enumerate(calendar.month_name) if name}
MONTHS |= {name.lower(): i for i, name in enumerate(calendar.month_abbr) if name}
MONTHS |= {"sept": 9}
MONTHS |= {
    "janvier": 1,
    "février": 2,
    "mars": 3,
    "avril": 4,
    "mai": 5,
    "juin": 6,
    "juillet": 7,
    "août": 8,
    "septembre": 9,
    "octobre": 10,
    "novembre": 11,
    "décembre": 12,
}

AMBIGUOUS_SEASONS = {"Spring"}
TERM_STATUS_STATED, TERM_STATUS_AMBIGUOUS, TERM_STATUS_NOT_STATED = "stated", "ambiguous", "not_stated"
TERM_STATUS_INFERRED = "inferred"
MIN_TERM_YEAR = 2026
SEASON_START_MONTH = {"Winter": 1, "Spring": 5, "Summer": 5, "Fall": 9}

_SEASON = r"(?P<season>" + "|".join(SEASONS) + r")"
_SEASON2 = r"(?P<season2>" + "|".join(SEASONS) + r")"
_MONTH = "|".join(sorted(MONTHS, key=len, reverse=True))
_YEAR = r"(?:20\d\d)"

SEASON_YEAR = re.compile(
    rf"\b{_SEASON}\s*(?:term|session|semester|co-?op|internship)?\s*(?:of\s+)?[,'’-]?\s*"
    rf"(?P<year>{_YEAR}|['’]\d\d)\b"
    rf"|\b(?P<year2>{_YEAR})\s+{_SEASON2}\b",
    re.IGNORECASE,
)
SEASON_PAIR = re.compile(
    rf"\b{_SEASON}\s*(?:/|&|\+|-|–|and|et)\s*{_SEASON2}\s*(?:term|session|semester|co-?op|internship)?s?\s*"
    rf"(?:of\s+)?[,'’-]?\s*(?P<year>{_YEAR}|['’]\d\d)\b",
    re.IGNORECASE,
)
CALENDAR_ORDER = {"Winter": 0, "Spring": 1, "Summer": 2, "Fall": 3}
MONTH_RANGE = re.compile(
    rf"\b(?P<m1>{_MONTH})\.?\s*(?P<y1>{_YEAR})?\s*(?:-|–|—|to|through|until|à|au)\s*"
    rf"(?P<m2>{_MONTH})\.?\s*,?\s*(?P<y2>{_YEAR})\b",
    re.IGNORECASE,
)
START_MONTH = re.compile(
    rf"\b(?:start(?:ing)?(?:\s+(?:date|in|on))?\s*:?\s*(?:early\s+|mid-?\s*|late\s+)?)"
    rf"(?P<m1>{_MONTH})\.?\s*,?\s*(?P<y1>{_YEAR})\b"
    rf"|\b(?P<m2>{_MONTH})\.?\s*,?\s*(?P<y2>{_YEAR})\s+start\b",
    re.IGNORECASE,
)

MONTH_YEAR = re.compile(rf"\b(?P<m1>{_MONTH})\.?\s*,?\s*(?P<y1>{_YEAR})\b", re.IGNORECASE)
WORK_TERM_WORDS = re.compile(
    r"\b(?:co-?op|co op|intern(?:ship)?s?|stages?|stagiaires?|terms?|work terms?|placements?|start(?:s|ing)?|"
    r"begin(?:s|ning)?|commenc\w*|from|duration|session|semester|cohort)\b",
    re.IGNORECASE,
)
DEADLINE_BEFORE = re.compile(
    r"(?:apply|applications?|submit\w*|deadline|closes?|closing|due|posted|before|until|by|graduat\w*|"
    r"expected to graduate|class of)\W*(?:\w+\W+){0,2}$",
    re.IGNORECASE,
)
SENTENCE_END = re.compile(r"[.!?;\n•]")
# A graduation word up to ~60 characters before a date, in the same sentence. A degree
# being completed may sit up to ~160 characters back, after a list of fields: "on track to complete a
# Bachelor's degree in Computer Science, Mathematics, ... or Data Science between Fall 2028".
# Singular only: "summer interns" and "summer students" are usually about a program, not this role.
_WORK_TERM = r"(?:work\s+)?(?:co-?op|co op|intern(?:ship)?|term|session|semester|student|placement|stage)"
# A season with no year right after it, next to a work-term word; or a season alone in brackets.
SEASON_ONLY = re.compile(
    rf"\b{_SEASON}\s*-?\s*{_WORK_TERM}\b(?!\s*(?:of\s+)?[,'’-]?\s*(?:20\d\d|['’]\d\d))"
    rf"|\(\s*{_SEASON2}\s*\)"
    rf"|\b(?:stages?|stagiaires?)\s+d['’]\s*(?P<season3>été|ete|hiver|automne)\b",
    re.IGNORECASE,
)
# In a title, any season word counts.
SEASON_WORD = re.compile(rf"\b{_SEASON}\b", re.IGNORECASE)
BARE_YEAR = re.compile(r"(?<![\d/.-])(?P<year>20\d\d)(?![\d/.-])")
YEAR_NEAR_WORK_TERM = re.compile(
    r"\b(?P<y1>20\d\d)\s+(?:summer\s+|winter\s+|fall\s+)?(?:intern\w*|co-?op\w*|stages?)\b"
    r"|\b(?:intern\w*|co-?op\w*)\s*(?:program\s*)?\(?(?P<y2>20\d\d)\b",
    re.IGNORECASE,
)

GRADUATION_BEFORE = re.compile(
    r"\b(?:graduat\w*|convocation|diplôm\w*|fin d['’]études|expected to (?:complete|finish))\b[^.!?;\n•]{0,60}$"
    r"|\b(?:complet\w*|finish\w*|earn\w*) (?:a |an |your |their )?(?:\w+['’]?s? )?degree\b[^.!?;\n•]{0,160}$",
    re.IGNORECASE,
)


def season_for_month(month: int) -> str:
    if month <= 4:
        return "Winter"
    if month <= 8:
        return "Summer"
    return "Fall"


def _year(text: str) -> int:
    text = text.lstrip("'’")
    return int(text) if len(text) == 4 else 2000 + int(text)


@dataclass
class TermResult:
    terms: list[str] = field(default_factory=list)  # every distinct term, in order found
    start: dt.date | None = None
    end: dt.date | None = None
    evidence: str | None = None  # text of the first match
    dates_evidence: str | None = None  # text the dates came from
    ambiguous: list[str] = field(default_factory=list)  # e.g. "Spring 2027": kept as evidence, never mapped
    inferred: bool = False  # the terms come from a season with no year (see the module docstring)
    year: int | None = None  # the year of the first term, or a bare year ("Intern 2027") when there is no term

    @property
    def term(self) -> str | None:
        return self.terms[0] if self.terms else None

    @property
    def status(self) -> str:
        if self.terms:
            return TERM_STATUS_INFERRED if self.inferred else TERM_STATUS_STATED
        return TERM_STATUS_AMBIGUOUS if self.ambiguous else TERM_STATUS_NOT_STATED


def _sentence_before(text: str, at: int, reach: int = 120) -> str:
    before = text[max(0, at - reach) : at]
    cuts = list(SENTENCE_END.finditer(before))
    return before[cuts[-1].end() :] if cuts else before


def _sentence_after(text: str, at: int) -> str:
    after = text[at : at + 120]
    cut = SENTENCE_END.search(after)
    return after[: cut.start()] if cut else after


def _about_graduation(text: str, at: int) -> bool:
    return bool(GRADUATION_BEFORE.search(_sentence_before(text, at, reach=250)))


def _plain_month_counts(text: str, m: re.Match[str], in_title: bool) -> bool:
    """A month and year with no "start" or range around it: always in a title; in a
    description only beside work-term words and not right after a deadline word."""
    if in_title:
        return True
    before, after = _sentence_before(text, m.start()), _sentence_after(text, m.end())
    if DEADLINE_BEFORE.search(before):
        return False
    return bool(WORK_TERM_WORDS.search(before) or WORK_TERM_WORDS.search(after))


def _scan(text: str, result: TermResult, in_title: bool = False) -> None:
    hits: list[tuple[int, str, str]] = []  # (position, term, matched text)

    for m in MONTH_RANGE.finditer(text):
        if _about_graduation(text, m.start()):
            continue
        m1, m2 = MONTHS[m["m1"].lower()], MONTHS[m["m2"].lower()]
        y2 = int(m["y2"])
        y1 = int(m["y1"]) if m["y1"] else (y2 - 1 if m1 > m2 else y2)
        if y1 < MIN_TERM_YEAR:
            continue
        term = f"{season_for_month(m1)} {y1}"
        hits.append((m.start(), term, m.group(0)))
        if result.start is None:
            result.start = dt.date(y1, m1, 1)
            result.end = dt.date(y2, m2, calendar.monthrange(y2, m2)[1])
            result.dates_evidence = m.group(0)

    taken = [(m.start(), m.end()) for m in MONTH_RANGE.finditer(text)]

    for m in START_MONTH.finditer(text):
        if any(a <= m.start() < b for a, b in taken) or _about_graduation(text, m.start()):
            continue
        taken.append((m.start(), m.end()))
        month = MONTHS[(m["m1"] or m["m2"]).lower()]
        year = int(m["y1"] or m["y2"])
        if year < MIN_TERM_YEAR:
            continue
        hits.append((m.start(), f"{season_for_month(month)} {year}", m.group(0)))
        if result.start is None:
            result.start = dt.date(year, month, 1)
            result.dates_evidence = m.group(0)

    for m in MONTH_YEAR.finditer(text):
        if (
            any(a <= m.start() < b for a, b in taken)
            or _about_graduation(text, m.start())
            or not _plain_month_counts(text, m, in_title)
        ):
            continue
        month, year = MONTHS[m["m1"].lower()], int(m["y1"])
        if year < MIN_TERM_YEAR:
            continue
        hits.append((m.start(), f"{season_for_month(month)} {year}", m.group(0)))
        if result.start is None:
            result.start = dt.date(year, month, 1)
            result.dates_evidence = m.group(0)

    pairs = []
    for m in SEASON_PAIR.finditer(text):
        pairs.append((m.start(), m.end()))
        if _about_graduation(text, m.start()):
            continue
        first, second = SEASONS[m["season"].lower()], SEASONS[m["season2"].lower()]
        if {first, second} & AMBIGUOUS_SEASONS:
            if m.group(0) not in result.ambiguous:
                result.ambiguous.append(m.group(0))
            continue
        year = _year(m["year"])
        if year < MIN_TERM_YEAR:
            continue
        hits.append((m.start(), f"{first} {year}", m.group(0)))
        rolls = CALENDAR_ORDER[second] < CALENDAR_ORDER[first]
        hits.append((m.start(), f"{second} {year + 1 if rolls else year}", m.group(0)))

    for m in SEASON_YEAR.finditer(text):
        if any(a <= m.start() < b for a, b in pairs) or _about_graduation(text, m.start()):
            continue
        season = SEASONS[(m["season"] or m["season2"]).lower()]
        if _year(m["year"] or m["year2"]) < MIN_TERM_YEAR:
            continue
        if season in AMBIGUOUS_SEASONS:
            if m.group(0) not in result.ambiguous:
                result.ambiguous.append(m.group(0))
            continue
        hits.append((m.start(), f"{season} {_year(m['year'] or m['year2'])}", m.group(0)))

    for _, term, matched in sorted(hits, key=lambda h: h[0]):  # stable: a pair keeps its order
        if term not in result.terms:
            result.terms.append(term)
            if result.evidence is None:
                result.evidence = matched


def _bare_year(title: str, description: str) -> int | None:
    """A year the posting gives without a season: any year in the title, or one next to
    "internship"/"co-op" in the description. Years before MIN_TERM_YEAR are ignored."""
    years = [int(m["year"]) for m in BARE_YEAR.finditer(title)]
    years += [int(m["y1"] or m["y2"]) for m in YEAR_NEAR_WORK_TERM.finditer(description)]
    years = [y for y in years if y >= MIN_TERM_YEAR]
    return years[0] if years else None


def next_season_year(season: str, reference: dt.date) -> int:
    """The year of the next term of `season` that starts after `reference`."""
    start = dt.date(reference.year, SEASON_START_MONTH[season], 1)
    return reference.year if start > reference else reference.year + 1


def _infer(title: str, description: str, result: TermResult, reference: dt.date) -> None:
    """Seasons with no year, title first, as inferred terms (see the module docstring)."""
    found: list[tuple[str, str]] = []  # (season, matched text)
    for m in SEASON_WORD.finditer(title):
        found.append((SEASONS[m["season"].lower()], m.group(0)))
    from_description = []
    for m in SEASON_ONLY.finditer(description):
        if not _about_graduation(description, m.start()):
            word = m["season"] or m["season2"] or m["season3"]
            from_description.append((SEASONS[word.lower()], m.group(0)))
    # A description naming several seasons ("Winter Term: Jan-Apr... Summer Term: May-Aug") describes a
    # program, not this role's term; one season is used only when it is the only one named.
    if not found and len({season for season, _ in from_description}) == 1:
        found = from_description
    for season, matched in found:
        if season in AMBIGUOUS_SEASONS:
            if matched not in result.ambiguous:
                result.ambiguous.append(matched)
            continue
        year = result.year if result.year else next_season_year(season, reference)
        term = f"{season} {year}"
        if term not in result.terms:
            result.terms.append(term)
            result.evidence = result.evidence or matched
            result.inferred = True


def extract_term(title: str, description: str, reference: dt.date | None = None) -> TermResult:
    """Terms from the title come first; the description adds any others.

    With a reference date, a season with no year is inferred when nothing else is found.
    """
    result = TermResult()
    _scan(title, result, in_title=True)
    _scan(description, result)
    if not result.terms:
        result.year = _bare_year(title, description)
        if reference is not None:
            _infer(title, description, result, reference)
    if result.terms:
        result.year = int(result.terms[0].rsplit(" ", 1)[1])
    return result


TERM_END_MONTH = {"Winter": 4, "Summer": 8, "Fall": 12}


def term_end_date(term: str) -> dt.date | None:
    """Last day of a named term on the school calendar: "Winter 2026" ends 2026-04-30."""
    season, _, year = term.partition(" ")
    month = TERM_END_MONTH.get(season)
    if month is None or not year.isdigit():
        return None
    return dt.date(int(year), month, calendar.monthrange(int(year), month)[1])


def term_start_date(term: str) -> dt.date | None:
    """First day of a named term on the school calendar: "Fall 2026" starts 2026-09-01. None for Spring."""
    season, _, year = term.partition(" ")
    if season in AMBIGUOUS_SEASONS or season not in SEASON_START_MONTH or not year.isdigit():
        return None
    return dt.date(int(year), SEASON_START_MONTH[season], 1)


def term_started(terms: list[str], term_start: dt.date | None, today: dt.date) -> bool:
    """True when the work term had already started before today.

    A stated start date decides; otherwise every named term must have started, so a posting
    open for "Fall 2026 or Winter 2027" is not flagged until January.
    """
    if term_start is not None:
        return term_start < today
    starts = [term_start_date(t) for t in terms]
    return bool(starts) and all(s is not None and s < today for s in starts)


def term_in_past(terms: list[str], term_end: dt.date | None, posted: dt.date | None) -> bool:
    """True when every stated term had ended before the posting date. The term itself is never changed."""
    if posted is None or not terms:
        return False
    ends = [term_end_date(t) for t in terms]
    if term_end is not None:
        ends[0] = max(term_end, ends[0]) if ends[0] else term_end
    return all(end is not None and end < posted for end in ends)
