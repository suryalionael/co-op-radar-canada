"""Tests for the rule-based extractors. Text is written in the style of real postings."""

from __future__ import annotations

import datetime as dt

import pytest

from pipeline.extract.duration import extract_duration, find_stated
from pipeline.extract.province import extract_location
from pipeline.extract.role_type import extract_role_type
from pipeline.extract.student import is_student_role
from pipeline.extract.term import extract_term, term_end_date, term_in_past, term_started
from pipeline.extract.track import extract_track
from pipeline.models import DurationStatus, Province, Remote, RoleType, Track

# --- Term -----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("title", "description", "terms"),
    [
        ("Software Developer Co-op (Summer 2027)", "", ["Summer 2027"]),
        ("Data Intern", "This is a Fall term 2026 opportunity.", ["Fall 2026"]),
        ("Intern", "Join us for Winter '27!", ["Winter 2027"]),
        ("Intern", "Our 2027 Summer cohort starts soon.", ["Summer 2027"]),
        ("Stagiaire", "Stage d'été 2027 à Montréal", ["Summer 2027"]),
        ("Co-op", "Available terms: Summer 2027 or Fall 2027.", ["Summer 2027", "Fall 2027"]),
        ("Intern", "We hire summer interns every year.", []),
        ("Intern", "", []),
    ],
)
def test_terms(title: str, description: str, terms: list[str]) -> None:
    assert extract_term(title, description).terms == terms


@pytest.mark.parametrize(
    ("title", "description", "terms"),
    [
        # Start months map to the school calendar: Jan–Apr Winter, May–Aug Summer, Sep–Dec Fall.
        ("May 2027 GIS Co-op", "", ["Summer 2027"]),
        ("Co-op Student", "The co-op starts May 2027.", ["Summer 2027"]),
        ("Co-op Student", "Starting May 2027, you will join the team.", ["Summer 2027"]),
        ("Intern", "This work term runs January–April 2027.", ["Winter 2027"]),
        ("Co-op (Jan 2027)", "", ["Winter 2027"]),
        ("Intern (Winter/January 2027, 8 Months)", "", ["Winter 2027"]),
        ("Developer Co-op", "Our September 2027 co-op cohort.", ["Fall 2027"]),
        ("Co-op Student", "Placement: December 2027.", ["Fall 2027"]),
        # A month and year in the description that is a deadline or a date, not a term.
        ("Co-op Student", "Please apply by May 2027.", []),
        ("Co-op Student", "Applications close January 2027 for this co-op.", []),
        ("Intern", "Open to students graduating in May 2027.", []),
        ("Analyst", "Our office opened in May 2019.", []),
    ],
)
def test_month_and_year_terms(title: str, description: str, terms: list[str]) -> None:
    assert extract_term(title, description).terms == terms


@pytest.mark.parametrize(
    ("title", "description", "terms"),
    [
        # Real wording from live postings (#10): graduation dates are not work terms.
        (
            "Software Engineer Intern, Backend (Summer 2027 - Toronto)",
            "Currently pursuing a Bachelor's or Master's degree in Computer Science from a university in Canada "
            "(required), with a graduation date between December 2027 and Summer 2028.",
            ["Summer 2027"],
        ),
        (
            "Software Engineering Intern (2027)",
            "You will graduate in fall 2027 or spring 2028 with a degree in Computer Science, Engineering, "
            "or a related subject.",
            [],
        ),
        (
            "Data Analyst, Intern",
            "Pursuing a degree with the expectation of graduating in December 2027 or spring/summer 2028.",
            [],
        ),
        (
            "Développeur Logiciels (Stagiaire), Backend (l'été 2027 - Montreal)",
            "Avec une date de graduation prévue entre décembre 2027 et l'été 2028.",
            ["Summer 2027"],
        ),
        (
            "Stagiaire en ingénierie d'industrialisation (été 2027)",
            "Baccalauréat en génie mécanique, avec une fin d'études prévue entre décembre 2027 et l'été 2028 "
            "(obligatoire).",
            ["Summer 2027"],
        ),
        # A degree mentioned in passing does not hide a real term.
        ("Intern", "Students pursuing a degree can join our Summer 2027 internship.", ["Summer 2027"]),
        # No year, or a year with no season: no term (#10 item 4).
        ("Software Engineer, Intern (Summer or Winter)", "", []),
        (
            "Software Engineering Internship",
            "Currently a junior-year student on track to complete a Bachelor’s degree in Computer Science, "
            "Mathematics, Software Engineering, Physics, or Data Science "
            "between Spring/Summer/Fall 2028 or Winter 2029.",
            [],
        ),
        ("Software Engineering Intern 2027 (Toronto)", "", []),
    ],
)
def test_graduation_dates_are_not_terms(title: str, description: str, terms: list[str]) -> None:
    assert extract_term(title, description).terms == terms


def test_spring_is_ambiguous_and_not_mapped() -> None:
    r = extract_term("Software Intern (Spring 2027)", "")
    assert r.terms == [] and r.term is None
    assert r.status == "ambiguous"
    assert r.ambiguous == ["Spring 2027"]


def test_spring_beside_a_clear_term() -> None:
    r = extract_term("Co-op, Spring 2027", "Also open for Summer 2027.")
    assert r.terms == ["Summer 2027"]
    assert r.status == "stated"
    assert r.ambiguous == ["Spring 2027"]


@pytest.mark.parametrize(
    ("title", "description", "terms"),
    [
        # one year shared by two seasons belongs to the first; a season earlier in the year rolls over
        (
            "Research Intern",
            "Duration: Fall/Winter 2026 co-op — 8 months, flexible start September 2026",
            ["Fall 2026", "Winter 2027"],
        ),
        ("Co-op (Summer/Fall 2027)", "", ["Summer 2027", "Fall 2027"]),
        ("Co-op (Winter & Summer 2027)", "", ["Winter 2027", "Summer 2027"]),
        ("Stagiaire, automne et hiver 2026", "", ["Fall 2026", "Winter 2027"]),
        ("Intern, Fall 2026 / Winter 2027", "", ["Fall 2026", "Winter 2027"]),  # two full terms, unchanged
        ("Intern (Winter/January 2027)", "", ["Winter 2027"]),  # a month, not a second season
    ],
)
def test_season_pairs(title: str, description: str, terms: list[str]) -> None:
    assert extract_term(title, description).terms == terms


def test_season_pair_with_spring_is_ambiguous() -> None:
    r = extract_term("Co-op (Spring/Summer 2027)", "")
    assert r.terms == []
    assert r.ambiguous == ["Spring/Summer 2027"]


def test_term_end_dates() -> None:
    assert term_end_date("Winter 2026") == dt.date(2026, 4, 30)
    assert term_end_date("Summer 2027") == dt.date(2027, 8, 31)
    assert term_end_date("Fall 2027") == dt.date(2027, 12, 31)
    assert term_end_date("Spring 2027") is None


def test_term_in_past_flag() -> None:
    october = dt.date(2026, 10, 15)
    assert term_in_past(["Winter 2026"], None, october)  # stated term ended before it was posted
    assert not term_in_past(["Winter 2027"], None, october)
    assert not term_in_past(["Fall 2026"], None, october)  # still running
    assert not term_in_past(["Winter 2026", "Winter 2027"], None, october)  # one option is still ahead
    assert not term_in_past([], None, october)
    assert not term_in_past(["Winter 2026"], None, None)


def test_title_term_comes_first() -> None:
    r = extract_term("Co-op, Fall 2027", "Our Summer 2027 cohort is full.")
    assert r.term == "Fall 2027"
    assert r.terms == ["Fall 2027", "Summer 2027"]
    assert r.evidence == "Fall 2027"


def test_month_range_gives_term_and_dates() -> None:
    r = extract_term("Co-op Student", "The work term runs May–August 2027.")
    assert r.term == "Summer 2027"
    assert (r.start, r.end) == (dt.date(2027, 5, 1), dt.date(2027, 8, 31))
    assert r.dates_evidence == "May–August 2027"


def test_month_range_across_years() -> None:
    r = extract_term("Intern", "From September 2026 to April 2027, you will...")
    assert r.term == "Fall 2026"
    assert (r.start, r.end) == (dt.date(2026, 9, 1), dt.date(2027, 4, 30))


def test_month_range_with_implied_first_year() -> None:
    r = extract_term("Intern", "Term: September - April 2027")
    assert r.start == dt.date(2026, 9, 1)


def test_start_month() -> None:
    r = extract_term("Intern", "Start date: January 2027")
    assert r.term == "Winter 2027"
    assert r.start == dt.date(2027, 1, 1)
    assert r.end is None
    assert extract_term("Intern", "This is a May 2027 start.").term == "Summer 2027"


# --- Duration -------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "options"),
    [
        ("This is a 4-month co-op position.", [4.0]),
        ("We offer 4, 8 or 12-month terms.", [4.0, 8.0, 12.0]),
        ("Co-op terms are 4 or 8 months long.", [4.0, 8.0]),
        ("The internship runs for 16 weeks.", [4.0]),
        ("A twelve-month internship in our data team.", [12.0]),
        ("Duration: 8 months", [8.0]),
        ("Length of term: 4 months (May to August)", [4.0]),
        ("Stage de 4 mois à Montréal", [4.0]),
        ("This 12 week internship pays well.", [3.0]),
        ("Work term: 4/8 months", [4.0, 8.0]),
        # Misses found in the evaluation (docs/evaluation.md)
        ("You will work 37,5 hours/week for 4 months.", [4.0]),  # Behaviour Interactive
        ("Join us for a full-time4 month internship.", [4.0]),  # Cohere
        ("The internship lasts approx. 16 weeks.", [4.0]),  # TELUS Digital
        ("This is at least a 4 month term.", [4.0]),  # Fullscript
        ("A 12–16 week internship.", [3.0, 4.0]),  # Yotta Labs
        ("Internship stipend: $6000.00 per month for 3 months.", [3.0]),  # Brave
        ("Internship length (e.g. 4 months) varies.", [4.0]),
        ("The internship lasts Approx. 16 weeks.", [4.0]),
    ],
)
def test_stated_durations(text: str, options: list[float]) -> None:
    assert sorted(set(find_stated(text)[0])) == options


@pytest.mark.parametrize(
    "text",
    [
        "6+ months of experience with Python.",
        "You have 6 months of experience in a co-op role.",
        "Interns get 2 weeks of vacation.",
        "Co-op students complete a 2-week onboarding program.",
        "Applications are reviewed within 3 months of the posting date.",
        "The role includes a 3-month probation period.",
        "Must have at least 4 months remaining in your program.",
        "We were founded 18 months ago.",
        "12 months of parental leave for every employee.",
        "Our team shipped 3 products in 6 months.",
        "Salary review every 6 months.",
        "Strong preference for students available for an 8-month co-op term.",  # Moment Energy
        "Must have at least 4 months of experience as an intern.",
        "Python3 months of fun",
    ],
)
def test_not_a_duration(text: str) -> None:
    assert find_stated(text)[0] == []


def test_duration_status_stated_keeps_evidence() -> None:
    r = extract_duration("Data Co-op (4 months)", "Join our 4-month co-op.")
    assert r.status is DurationStatus.stated
    assert r.options_months == [4.0]
    assert r.evidence == "4 months | 4-month"


def test_duration_inferred_from_dates() -> None:
    r = extract_duration("Co-op", "", dt.date(2027, 5, 1), dt.date(2027, 8, 31), "May–August 2027")
    assert (r.status, r.options_months, r.evidence) == (DurationStatus.inferred_from_dates, [4.0], "May–August 2027")


def test_stated_beats_dates() -> None:
    r = extract_duration("Co-op", "An 8-month co-op.", dt.date(2027, 5, 1), dt.date(2027, 8, 31))
    assert (r.status, r.options_months) == (DurationStatus.stated, [8.0])


def test_duration_not_stated() -> None:
    r = extract_duration("Software Intern", "Great team, great perks.")
    assert (r.status, r.options_months, r.evidence) == (DurationStatus.not_stated, [], None)


@pytest.mark.parametrize(
    ("text", "months", "is_range"),
    [
        ("This is a 4 months co-op.", [4.0], False),
        ("An 8-month co-op term.", [8.0], False),
        ("A 16months co-op placement.", [16.0], False),
        ("Internship length: 12 Months.", [12.0], False),
        ("Data Analyst Intern (8–12 months)", [8.0, 12.0], True),
        ("Co-op term of 8 to 12 months.", [8.0, 12.0], True),
        ("Co-op terms of 4 or 8 months.", [4.0, 8.0], False),
        ("Co-op terms of 4, 8 or 12 months.", [4.0, 8.0, 12.0], False),
        ("This internship is for 4-16 months.", [4.0, 16.0], True),  # Kepler, #10
        ("A 3-6 month internship.", [3.0, 6.0], True),  # Cohere, #10
    ],
)
def test_duration_patterns_and_ranges(text: str, months: list[float], is_range: bool) -> None:
    r = extract_duration(text, "")
    assert (r.options_months, r.status, r.is_range) == (months, DurationStatus.stated, is_range)


# --- Location and remote --------------------------------------------------------


@pytest.mark.parametrize(
    ("location", "in_canada", "provinces"),
    [
        ("Toronto, ON", True, [Province.ON]),
        ("Toronto, Ontario, Canada", True, [Province.ON]),
        ("Vancouver / Toronto", True, [Province.BC, Province.ON]),
        ("Montréal, QC / New York", True, [Province.QC]),
        ("North Vancouver, BC", True, [Province.BC]),
        ("Quebec City", True, [Province.QC]),
        ("London, ON", True, [Province.ON]),
        ("London, UK", False, []),
        ("Remote - Canada", True, [Province.REMOTE_CA]),
        ("Remote - Ontario", True, [Province.ON]),
        ("Canada", True, []),
        ("Remote", False, []),
        ("San Francisco, CA", False, []),
    ],
)
def test_location(location: str, in_canada: bool, provinces: list[Province]) -> None:
    r = extract_location(location)
    assert (r.in_canada, r.provinces) == (in_canada, provinces)


def test_province_is_first_or_unknown() -> None:
    assert extract_location("Calgary / Edmonton").province is Province.AB
    assert extract_location("Canada").province is Province.UNKNOWN


@pytest.mark.parametrize(
    ("location", "hint", "remote"),
    [
        ("Remote - Canada", "", Remote.remote),
        ("Toronto, ON (Hybrid)", "", Remote.hybrid),
        ("Toronto, ON", "Hybrid", Remote.hybrid),
        ("Toronto, ON", "On-site", Remote.onsite),
        ("Toronto, ON", "", Remote.unknown),
    ],
)
def test_remote(location: str, hint: str, remote: Remote) -> None:
    assert extract_location(location, hint).remote is remote


# --- Track and student role -----------------------------------------------------


@pytest.mark.parametrize(
    ("title", "track"),
    [
        ("Machine Learning Engineer Intern", Track.ml_ai),
        ("AI Research Intern", Track.ml_ai),
        ("Data Engineering Co-op", Track.data_eng),
        ("Data Scientist Intern", Track.data_science),
        ("Data Analyst Co-op", Track.data_analytics),
        ("Business Intelligence Intern", Track.data_analytics),
        ("Software Developer Co-op", Track.software),
        ("Backend Engineering Intern", Track.software),
        ("Mechanical Engineering Intern", Track.hardware),
        ("Civil Engineering Intern", Track.other),
        ("Marketing Co-op", Track.business_ops),
        ("Finance Intern", Track.business_ops),
    ],
)
def test_track_from_title(title: str, track: Track) -> None:
    assert extract_track(title, "")[0] is track


def test_track_falls_back_to_description() -> None:
    description = "You will build data pipelines and ETL jobs. Experience with ETL tools and Airflow is a plus."
    assert extract_track("Co-op Student, Summer 2027", description)[0] is Track.data_eng
    assert extract_track("Co-op Student", "One mention of software.")[0] is Track.other


AI_BOILERPLATE = "We use AI everywhere. AI tools, AI agents and AI-first teams. Data drives our analytics."


@pytest.mark.parametrize(
    ("title", "track"),
    [
        # Known errors in the Dec 12 data (the old rules gave the track in the comment).
        ("Graphic Design Intern", Track.design),  # data_analytics
        ("UX Research Intern (Summer 2027)", Track.design),  # data_analytics
        ("Content Design Intern (Summer 2027)", Track.design),  # ml_ai
        ("Intern - Strategic Sourcing & Third-Party Management , Winter 2027", Track.business_ops),  # ml_ai
        ("Hardware Field Quality Engineer Intern (Summer 2027)", Track.hardware),  # data_analytics
        ("Industrialization Engineer Intern (Summer 2027)", Track.hardware),  # software
        # Design beats AI in the title; chip design is hardware, not design.
        ("Product Design Intern for AI and Human Agents Platform", Track.design),
        ("Product Graphic Designer - Internship Winter 2027", Track.design),
        ("Design Verification Engineer Intern (Toronto)", Track.hardware),
        ("FPGA Digital Design Engineering Intern (May 2027)", Track.hardware),
        ("Hardware Intern - AI HW & SoC (Canada)", Track.hardware),
        ("Stagiaire en ingénierie de la qualité terrain, matériel (été 2027)", Track.hardware),
        ("Systems Intern - Validation, Software, Design, Architecture & Packaging", Track.software),
        ("Stagiaire en programmation UI / UI programming intern", Track.software),
        # Generic words no longer decide.
        ("Developer Intern, Data Security - Winter 2027", Track.software),
        ("Intern - Marketing (Web)", Track.business_ops),
        ("Intern - Office Experience and Facilities Winter 2027", Track.business_ops),
        ("IT Intern, IT Support - Winter 2027", Track.other),
        ("Software Engineer Intern, Machine Learning (Summer 2027 - Toronto)", Track.ml_ai),
    ],
)
def test_track_title_decides(title: str, track: Track) -> None:
    assert extract_track(title, AI_BOILERPLATE)[0] is track


def test_track_ai_boilerplate_in_description_is_not_ml() -> None:
    assert extract_track("Internship", AI_BOILERPLATE)[0] is Track.other
    assert extract_track("Growth Intern (Winter 2027)", AI_BOILERPLATE)[0] is Track.business_ops


def test_track_description_breaks_a_tie_within_the_title_family() -> None:
    chips = "Validate silicon bring-up. Debug the SoC, read schematics and use an oscilloscope on the PCB."
    assert extract_track("System Validation Engineer Intern", chips)[0] is Track.hardware
    assert extract_track("System Validation Engineer Intern", "Write tests.")[0] is Track.software
    # The description cannot leave the family the title names: "Engineer" never becomes design.
    figma = "Figma prototypes, wireframes, usability tests, Figma, Figma."
    assert extract_track("Test Engineering Co-op", figma)[0] is Track.software
    # CAD in a description is usually Canadian dollars, not drafting software.
    assert extract_track("Test Engineering Co-op", "Pay: $25 CAD. CAD 30. CAD hourly.")[0] is Track.software


@pytest.mark.parametrize(
    ("title", "student"),
    [
        ("Software Engineering Intern", True),
        ("Co-op Developer", True),
        ("Summer Student - Operations", True),
        ("Summer Analyst", True),
        ("Stagiaire en données", True),
        ("Internal Tools Engineer", False),
        ("Senior Software Engineer", False),
        ("Summer Campaign Manager", False),
    ],
)
def test_student_role(title: str, student: bool) -> None:
    assert is_student_role(title)[0] is student


# --- Role type (ADR 0008) --------------------------------------------------------


@pytest.mark.parametrize(
    ("title", "employment_type", "role_type"),
    [
        # Regression cases: substring matching would call these student roles.
        ("Internal Audit Analyst", None, RoleType.none),
        ("International Payments Analyst", None, RoleType.none),
        ("Cooperative Housing Coordinator", None, RoleType.none),
        ("Early Stage Investment Associate", None, RoleType.none),
        ("Student Success Manager", None, RoleType.none),
        ("Manager, Services for Students", None, RoleType.none),
        # Real student titles still match.
        ("Data Science Intern", "", RoleType.intern),
        ("Data Science Intern", None, RoleType.intern),
        ("Software Developer (Co-op Opportunities)", None, RoleType.coop),
        ("Internal Communications Co-op", None, RoleType.coop),
        ("Coop Software Developer", None, RoleType.coop),
        ("Engineering Interns", None, RoleType.intern),
        ("Stage en développement logiciel", None, RoleType.intern),
        ("Summer Student - Operations", None, RoleType.student),
        ("Student, IT Support", None, RoleType.student),
        # The structured employment type is the first signal.
        ("Data Analyst", "Coop Student", RoleType.coop),
        ("Platform Engineer", "Intern", RoleType.intern),
        ("Analyst", "Intern/Student", RoleType.intern),
        ("Analyst", "Student", RoleType.student),
        ("Software Engineering Intern", "Full-time", RoleType.intern),  # a default "Full-time" is no signal
        ("Senior Engineer", "FullTime", RoleType.none),
        # Ashby's fixed list has no co-op value, so a co-op title refines "Intern".
        ("Software Engineer, Backend (Co-op)", "Intern", RoleType.coop),
    ],
)
def test_role_type(title: str, employment_type: str | None, role_type: RoleType) -> None:
    assert extract_role_type(title, "", employment_type).role_type is role_type


def test_role_type_records_the_field_that_matched() -> None:
    structured = extract_role_type("Data Analyst", "", "Coop Student")
    assert (structured.field, structured.evidence) == ("employment_type", "Coop")
    titled = extract_role_type("Data Science Intern", "", "")
    assert (titled.field, titled.evidence) == ("title", "Intern")


def test_description_only_refines_a_student_role() -> None:
    co_op = "This is a 4-month co-op work term."
    refined = extract_role_type("Summer Student, Engineering", co_op)
    assert (refined.role_type, refined.field, refined.evidence) == (RoleType.coop, "description", "co-op")
    # A senior role that mentions the co-op program is not a student role.
    assert (
        extract_role_type("Senior Software Engineer", "You will mentor our co-op students.").role_type is RoleType.none
    )
    # An intern title is not overridden by the description.
    assert extract_role_type("Data Intern", "Open to co-op students.").role_type is RoleType.intern


# --- Evidence quotes ------------------------------------------------------------


def test_quote_context_cuts_at_words() -> None:
    from pipeline.extract import quote_context

    text = "We are a growing fintech in Toronto. This is a 4-month co-op on our analytics team, starting in May."
    quote = quote_context("4-month", text, width=20)
    assert quote == "…Toronto. This is a 4-month co-op on our…"
    assert quote_context("4-month", "A 4-month co-op") == "A 4-month co-op"
    assert quote_context("missing", text) is None


def test_extract_posting_adds_contexts() -> None:
    from pipeline.extract import extract_posting
    from pipeline.models import RawPosting, Source

    raw = RawPosting(
        source=Source.greenhouse, board_token="a", employer_id="a", source_job_id="1",
        title="Data Co-op (Summer 2027)", url="u", location_raw="Toronto, ON",
    )  # fmt: skip
    fields = extract_posting(raw, "<p>This is a 4-month co-op on our analytics team.</p>")
    assert fields["evidence"]["term_context"] == "Data Co-op (Summer 2027)"
    assert fields["evidence"]["duration_context"] == "This is a 4-month co-op on our analytics team."


# --- Seasons without a year, bare years, old years, terms already started --------

DEC_12 = dt.date(2026, 12, 12)


@pytest.mark.parametrize(
    ("title", "description", "terms"),
    [
        ("Firmware Engineer Intern Summer Co-op", "", ["Summer 2027"]),
        ("Firmware Engineer Intern Fall Co-op", "", ["Fall 2027"]),
        ("Software Engineer, Intern (Summer)", "", ["Summer 2027"]),
        ("Software Engineering Intern - Waterloo University - Winter Session", "", ["Winter 2027"]),
        ("Intern", "This is a summer internship on our payments team.", ["Summer 2027"]),
        ("Intern (Summer) - 2027", "", ["Summer 2027"]),  # the bare year gives the season its year
    ],
)
def test_season_without_year_is_inferred(title: str, description: str, terms: list[str]) -> None:
    r = extract_term(title, description, reference=DEC_12)
    assert r.terms == terms and r.status == "inferred"


def test_season_inference_counts_from_the_reference_day() -> None:
    assert extract_term("Summer Co-op", "", reference=dt.date(2026, 3, 1)).terms == ["Summer 2026"]
    assert extract_term("Summer Co-op", "", reference=dt.date(2026, 5, 1)).terms == ["Summer 2027"]
    assert extract_term("Summer Co-op", "").terms == []  # no reference, no guess


def test_season_inference_never_overrides_a_stated_term_or_maps_spring() -> None:
    r = extract_term("Fall Co-op", "The term runs January to April 2027.", reference=DEC_12)
    assert r.terms == ["Winter 2027"] and r.status == "stated"
    r = extract_term("Firmware Engineer Intern Spring Co-Op", "", reference=DEC_12)
    assert r.terms == [] and r.status == "ambiguous"
    # A program blurb in the plural is not this role's term.
    assert extract_term("Intern", "We hire summer interns every year.", reference=DEC_12).terms == []


@pytest.mark.parametrize(
    ("title", "description", "year"),
    [
        ("Software Engineering Intern 2027 (Toronto)", "", 2027),
        ("AI/ML Engineer Intern (2027)", "", 2027),
        ("Research Intern", "Our 2027 internship program runs in Toronto.", 2027),
        ("Software Intern", "Founded in 2019.", None),
    ],
)
def test_bare_year_is_kept_without_a_term(title: str, description: str, year: int | None) -> None:
    r = extract_term(title, description, reference=DEC_12)
    assert r.terms == [] and r.status == "not_stated" and r.year == year


def test_years_before_2026_are_ignored() -> None:
    r = extract_term("Software Engineer, Intern (Summer 2027) - TOR", "Our team grew a lot since Summer 2024.")
    assert r.terms == ["Summer 2027"] and r.year == 2027
    assert extract_term("Intern", "This co-op runs May to August 2025.").terms == []


def test_term_started() -> None:
    # Block: an 8-month Fall/Winter term starting 2026-09-01 is flagged on Dec 12.
    assert term_started(["Fall 2026", "Winter 2027"], dt.date(2026, 9, 1), DEC_12)
    assert not term_started(["Winter 2027"], dt.date(2027, 1, 4), DEC_12)
    assert term_started(["Fall 2026"], None, DEC_12)
    assert not term_started(["Fall 2026", "Winter 2027"], None, DEC_12)  # Winter has not started yet
    assert not term_started([], None, DEC_12)


@pytest.mark.parametrize(
    ("title", "employment_type", "student"),
    [
        ("VP, Co-op Marketing", None, False),  # inflated Kensington Tours in top_companies
        ("Team Lead, Co-op Program", None, False),
        ("Director, Student Programs", None, False),
        ("Senior Software Engineer", None, False),
        ("Head of Internship Recruiting", None, False),
        ("Co-op Marketing Specialist", None, False),
        ("Operations Product Manager Co-Op", None, True),  # Kabam: a real co-op
        ("Product Manager Intern", None, True),
        ("Influencer Manager Coordinator - Internship Winter 2027", None, True),
        ("Senior Analyst", "Intern", True),  # the board's structured field says intern
    ],
)
def test_senior_titles_need_a_student_word(title: str, employment_type: str | None, student: bool) -> None:
    assert extract_role_type(title, "", employment_type).is_student_role is student


def test_description_listing_every_season_infers_nothing() -> None:
    blurb = "We hire for 3 terms. Winter Term: Jan-Apr. Summer Term: May-Aug. Fall Term: Sep-Dec."
    assert extract_term("Business Operations Intern", blurb, reference=DEC_12).terms == []
    assert extract_term("Intern", "This is a fall term placement.", reference=DEC_12).terms == ["Fall 2027"]
