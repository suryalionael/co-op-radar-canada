"""Ontario's posting disclosures: is the job a real vacancy, and is AI used to screen applicants?"""

from __future__ import annotations

import pytest

from pipeline.extract.disclosures import extract_disclosures


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("This posting is for an existing vacancy.", True),
        ("This job posting is for an open vacancy. Please note more below.", True),
        ("Position Status This posting represents an active, future internship vacancy on our team.", True),
        ("Position Type: Current Vacancy", True),
        ("This posting is not for an existing vacancy.", False),
        ("This posting does not represent an existing vacancy; we are building a talent pool.", False),
        ("We are building a pipeline of candidates for future vacancies.", False),
        ("Join a fast-growing team.", None),
    ],
)
def test_vacancy(text: str, expected: bool | None) -> None:
    d = extract_disclosures(text)
    assert d.existing_vacancy is expected
    assert (d.vacancy_evidence is None) == (expected is None)
    if d.vacancy_evidence:
        assert d.vacancy_evidence in text


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Please note that the company utilizes artificial intelligence to screen applicants for the position.", True),
        ("Boson AI uses artificial intelligence (AI) to help screen and assess applications for this position.", True),
        ("Lyft may use artificial intelligence to screen applicants, however, Lyft employees make the decision.", True),
        ("As part of our recruitment process, EQ uses AI to help screen, assess, and/or select applicants.", True),
        ("We do not use AI to screen, assess or select applicants for this position.", False),
        ("Artificial intelligence is not used to screen applicants.", False),
        ("You will build artificial intelligence models that assess credit risk.", None),
        ("Familiarity with AI observability and evaluation tools.", None),
    ],
)
def test_ai_screening(text: str, expected: bool | None) -> None:
    d = extract_disclosures(text)
    assert d.ai_screening is expected
    if d.ai_evidence:
        assert d.ai_evidence in text
