"""Who may apply: citizenship, clearance and sponsorship requirements, read from the posting's own words."""

from __future__ import annotations

import pytest

from pipeline.extract.work_auth import extract_work_auth


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("Applicants must be Canadian citizens or permanent residents.", "citizen_pr"),
        ("This position is open to Canadian citizens and permanent residents only.", "citizen_pr"),
        ("You must be a Canadian citizen to be considered.", "citizen_pr"),
        ("Must be able to obtain a Reliability Status security clearance.", "clearance"),
        ("Candidates must hold or be eligible for Secret clearance.", "clearance"),
        (
            "You must hold an existing right to work in your given location for the full duration of the internship"
            " - visa sponsorship or support is unavailable for this role",
            "no_sponsorship",
        ),
        ("We are unable to sponsor work permits for this role.", "no_sponsorship"),
        (
            "Because this role requires access to technologies subject to these laws, the offer may be contingent upon"
            " your citizenship/permanent residency status or ability to obtain prior license approval from the U.S."
            " Commerce Department.",
            "export_control",
        ),
        # Precedence: citizens-only wins over the softer lines.
        ("Visa sponsorship is not available. Applicants must be Canadian citizens.", "citizen_pr"),
    ],
)
def test_requirements(text: str, kind: str) -> None:
    found, evidence = extract_work_auth(text)
    assert found == kind
    assert evidence and evidence in text


@pytest.mark.parametrize(
    "text",
    [
        # Equal-opportunity lines name citizenship as a protected ground, not a requirement.
        "We hire without discrimination because of race, ancestry, place of origin, colour, ethnic origin, citizenship,"
        " creed, sex or age.",
        "We encourage applications from individuals of all abilities, ages, citizenships and gender identities.",
        # US-only sponsorship lines say nothing about Canada.
        "We are unable to hire candidates who require United States work authorization related to certain U.S. visa"
        " categories, or support future H-1B sponsorship at this time.",
        "Applicants must be legally authorized to work in the posting location for the duration of the internship.",
        "Manage social media advertisements for all events and sponsorships.",
        "You value reliability, ensured by testing.",
        "",
    ],
)
def test_not_a_requirement(text: str) -> None:
    assert extract_work_auth(text) == (None, None)
