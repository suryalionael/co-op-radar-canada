from __future__ import annotations

import pytest

from pipeline.extract.skills import SKILLS, extract_skills


def test_dictionary_size_and_unique_names() -> None:
    names = [name for name, _ in SKILLS]
    assert 80 <= len(names) <= 110 and len(set(names)) == len(names)


@pytest.mark.parametrize(
    ("text", "skills"),
    [
        ("Experience with Python, R, SQL and Tableau.", ["SQL", "Tableau", "R", "Python"]),
        ("Familiarity with C/C++ and embedded firmware.", ["C++", "C"]),
        ("Services written in Go and Rust.", ["Go", "Rust"]),
        ("Golang microservices on Kubernetes (k8s) and Docker.", ["Go", "Docker", "Kubernetes"]),
        ("Dashboards in PowerBI; models in scikit-learn and PyTorch.", ["Power BI", "scikit-learn", "PyTorch"]),
        ("Build RAG pipelines with large language models.", ["LLM", "RAG"]),
        ("Run A/B tests and use statistical methods.", ["statistics", "A/B testing"]),
        ("Use MySQL and PostgreSQL daily.", ["SQL"]),
        ("Strong JavaScript; some Java.", ["Java", "JavaScript"]),
    ],
)
def test_skills_found(text: str, skills: list[str]) -> None:
    assert extract_skills("Intern", text) == skills


@pytest.mark.parametrize(
    "text",
    [
        "You will excel in a fast team and excel at communication.",
        "Teams react quickly; a spark of curiosity helps.",
        "Go to market with our sales team.",  # "Go" outside a list
        "R&D team, Grade C or better.",
    ],
)
def test_everyday_words_are_not_skills(text: str) -> None:
    assert extract_skills("Intern", text) == []


def test_employer_name_is_not_a_skill() -> None:
    text = "Join Snowflake. Our Snowflake platform. SQL required."
    assert extract_skills("Intern", text, employer="snowflake") == ["SQL"]
    assert extract_skills("Intern", text, employer="acme") == ["SQL", "Snowflake"]


def test_title_counts_too() -> None:
    assert extract_skills("Python Developer Co-op", "") == ["Python"]
