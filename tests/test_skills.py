from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from pipeline.extract.skills import SKILLS, extract_skills

# site/tests/skills.test.ts runs the same cases, so the pipeline and the browser can't drift apart.
CASES = json.loads((Path(__file__).parent / "fixtures" / "skill_cases.json").read_text(encoding="utf-8"))


def test_dictionary_is_valid() -> None:
    names = [s["name"] for s in SKILLS]
    assert len(names) == len(set(names)) == 99
    assert all(s.keys() <= {"name", "exact", "any_case"} and len(s) >= 2 for s in SKILLS)
    assert "(?i" not in json.dumps(SKILLS)  # not every browser supports inline flags


@pytest.mark.parametrize("case", CASES, ids=lambda c: c["text"][:40])
def test_shared_cases(case: dict[str, Any]) -> None:
    assert extract_skills("", case["text"]) == case["skills"]


def test_employer_name_is_not_a_skill() -> None:
    text = "Join Snowflake. Our Snowflake platform. SQL required."
    assert extract_skills("Intern", text, employer="Snowflake") == ["SQL"]
    assert extract_skills("Intern", text, employer="Acme") == ["SQL", "Snowflake"]


def test_title_counts_too() -> None:
    assert extract_skills("Python Developer Co-op", "") == ["Python"]
