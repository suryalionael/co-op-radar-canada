"""Ontario job-posting disclosures (Employment Standards Act, in force since January 1, 2026).

A publicly advertised job in Ontario must say whether it is for an existing vacancy, and whether
artificial intelligence is used to screen, assess or select applicants. Many employers now write
the same lines in postings for other provinces too. Each answer is true, false or unknown (the
posting doesn't say), with the sentence as evidence. A "no" is checked before a "yes", so
"not for an existing vacancy" never reads as a vacancy.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

_SENTENCES = re.compile(r"(?<=[.!?;])\s+|\n+")

_VACANCY_NO = re.compile(
    r"\bnot\s+(?:for\s+|an?\s+|related\s+to\s+)*(?:an?\s+)?(?:existing|current|open)\s+vacanc"
    r"|(?:does\s+not|doesn't|do\s+not)\s+(?:represent|relate\s+to|reflect)\s+an?\s+(?:existing|current|open)"
    r"|\bfor\s+(?:potential\s+|anticipated\s+)?future\s+(?:vacancies|openings|opportunities)"
    r"|\bno\s+(?:existing|current)\s+vacanc",
    re.I,
)
_VACANCY_YES = re.compile(r"\b(?:existing|current|open|active)\b[^.;]{0,30}\bvacanc", re.I)

_AI = r"(?:artificial\s+intelligence|\bAI\b)"
_SCREEN = r"(?:screen|assess|select|evaluat|review|rank)"
_HIRING = re.compile(r"applica|applicant|candidat|recruit|r[ée]sum[ée]|hiring", re.I)
_AI_NO = re.compile(
    rf"(?:do|does|will)\s+not\s+(?:use|utili[sz]e|employ)\s+{_AI}|{_AI}[^.;]{{0,30}}\b(?:is|are)\s+not\s+used",
    re.I,
)
_AI_YES = re.compile(
    rf"(?:uses?|utili[sz]es?|leverages?|employs?|may\s+use|will\s+use)\s+(?:of\s+)?{_AI}[^.;]{{0,60}}{_SCREEN}"
    rf"|{_AI}[^.;]{{0,30}}(?:is|are|will\s+be|may\s+be)\s+used[^.;]{{0,20}}{_SCREEN}",
    re.I,
)


@dataclass(frozen=True)
class Disclosures:
    existing_vacancy: bool | None
    vacancy_evidence: str | None
    ai_screening: bool | None
    ai_evidence: str | None


def _first(
    sentences: list[str], no: re.Pattern[str], yes: re.Pattern[str], need: re.Pattern[str] | None
) -> tuple[bool | None, str | None]:
    for sentence in sentences:
        if need is not None and not need.search(sentence):
            continue
        if no.search(sentence):
            return False, sentence
        if yes.search(sentence):
            return True, sentence
    return None, None


def extract_disclosures(text: str) -> Disclosures:
    sentences = [s.strip() for s in _SENTENCES.split(text or "") if s.strip()]
    vacancy, vacancy_evidence = _first(sentences, _VACANCY_NO, _VACANCY_YES, None)
    ai, ai_evidence = _first(sentences, _AI_NO, _AI_YES, _HIRING)
    return Disclosures(vacancy, vacancy_evidence, ai, ai_evidence)
