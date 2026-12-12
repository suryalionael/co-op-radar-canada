"""Role-track extractor: the title decides; the description only breaks ties.

1. Strong title rules, checked in order; the first match wins. The more specific
   tracks come first: "Design Verification Engineer" is hardware, not design;
   "Product Design Intern for AI Agents" is design, not ml_ai; "Machine Learning
   Engineer" is ml_ai, not software.
2. Weak title words ("Engineer", "Systems", "Data", "Analyst", "Product", "Web")
   name a family of tracks without saying which. The description picks one track
   from that family if it clearly points there; otherwise the word's default is used
   ("Test Engineering Co-op" is software unless the description is about circuits).
3. A title with no track word at all ("Internship", "Co-op Student, Summer 2027")
   takes a track from the description only when it clearly points there, else other.

"Clearly points there" means at least MIN_DESCRIPTION_HITS hits on that track's
description words, and at least twice as many as the next track. Description words
are specific phrases ("machine learning", "Figma", "FPGA"), never bare "AI" or
"data": employer boilerplate mentions AI in almost every posting.

Acronyms (AI, ML, UX, IT, BI, HW, SoC) match in capitals only, so "ai" in another
word or language does not count.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from pipeline.models import Track

MIN_DESCRIPTION_HITS = 3


def _ci(pattern: str) -> re.Pattern[str]:
    return re.compile(pattern, re.IGNORECASE)


@dataclass(frozen=True)
class Rule:
    track: Track
    pattern: re.Pattern[str]
    unless: re.Pattern[str] | None = None  # the rule does not apply when the title also matches this


STRONG: list[Rule] = [
    # Engineering disciplines outside software and hardware stay other.
    Rule(
        Track.other,
        _ci(r"\b(?:civil|chemical|structural|geotechnical|mining|aerospace|environmental)\s+engineer(?:ing)?\b"),
    ),
    # Chips, circuits and physical engineering. Before design, so "Digital Design Engineer" is hardware.
    Rule(
        Track.hardware,
        re.compile(
            r"(?i:\b(?:hardware|design verification|digital design|physical design|analog|mixed[- ]signal|FPGA|"
            r"ASIC|silicon|RTL|PCB|circuits?|electronics?|electrical|mechanical|mechatronics?|controls engineer\w*|"
            r"manufacturing|industriali[sz]ation|matériel|électrique|mécanique)\b)"
            r"|\b(?:HW|SoC)\b"
        ),
    ),
    # Design and design research, unless the title is about engineering or programming.
    Rule(
        Track.design,
        re.compile(
            r"(?i:\b(?:design(?:er|ers)?|graphi(?:c|que)|animat(?:ion|or|eur)\w*|illustrat\w*|"
            r"user research\w*|design research\w*)\b)"
            r"|\b(?:UX|UI/UX|UX/UI)\b"
        ),
        unless=_ci(r"\b(?:engineer\w*|ingénieur\w*|verification|architecture|software|programm\w*|developer)\b"),
    ),
    Rule(
        Track.ml_ai,
        re.compile(
            r"(?i:\b(?:machine learning|deep learning|artificial intelligence|natural language|computer vision|"
            r"MLOps|applied scientist|research scientist|applied research|reinforcement learning|LLMs?|NLP)\b)"
            r"|\b(?:AI|ML|GenAI)\b"
        ),
    ),
    Rule(
        Track.data_eng,
        _ci(
            r"\b(?:data engineer(?:ing)?|analytics engineer(?:ing)?|data platform|data infrastructure|ETL|"
            r"data pipelines?|big data)\b"
        ),
    ),
    Rule(Track.data_science, _ci(r"\b(?:data scien(?:ce|tist)s?|quantitative|quant|statistic(?:s|ian))\b")),
    Rule(
        Track.data_analytics,
        re.compile(
            r"(?i:\b(?:data analy(?:st|tics|sis)|business intelligence|analytics|insights|reporting analyst|"
            r"business analyst)\b)|\bBI\b"
        ),
    ),
    # IT support and documentation fit no track; listed so the description cannot pull them into one.
    Rule(
        Track.other,
        re.compile(
            r"(?i:\b(?:tech(?:nical)? support|soutien technique|help ?desk|service desk|systems? administrator|"
            r"workplace services|documentation)\b)|\b(?:IT|TI)\b"
        ),
    ),
    Rule(
        Track.software,
        _ci(
            r"\b(?:software|logiciels?|developer|développeur\w*|programmer|programming|programmation|back-?end|"
            r"front-?end|full[- ]?stack|ios|android|devops|SRE|site reliability|QA|quality assurance|"
            r"test automation|automatisation des tests|firmware|embedded|security|cyber\w*|threat)\b"
        ),
    ),
    Rule(
        Track.business_ops,
        _ci(
            r"\b(?:business|operations|finance|financial|accounting|marketing|sales|product manag(?:er|ement)|"
            r"gestionnaire de produit|strateg\w*|human resources|HR|people|talent|recruit(?:ing|er|ment)|"
            r"customer success|supply chain|legal|communications|comms|public relations|partnerships?|"
            r"partner relations|procurement|sourcing|third-party|risk|compliance|credit|lending|portfolio|"
            r"payroll|events?|growth|revenue|influencer|coordinator|coordonnat\w*|project manag\w*|"
            r"program manag\w*|market research|social impact|facilities|office)\b"
        ),
    ),
]


@dataclass(frozen=True)
class Weak:
    pattern: re.Pattern[str]
    default: Track
    family: tuple[Track, ...]  # the tracks the description may choose between


WEAK: list[Weak] = [
    Weak(
        _ci(r"\b(?:engineer\w*|ingénie\w*|systems?|validation|research\w*|technical|tools?)\b"),
        Track.software,
        (Track.software, Track.hardware, Track.ml_ai, Track.data_eng),
    ),
    Weak(_ci(r"\b(?:web|mobile|cloud|infrastructure|platform)\b"), Track.software, (Track.software,)),
    Weak(
        _ci(r"\bdata\b"),
        Track.data_analytics,
        (Track.data_analytics, Track.data_eng, Track.data_science, Track.ml_ai),
    ),
    Weak(_ci(r"\b(?:analyst|analytique)\b"), Track.business_ops, (Track.business_ops, Track.data_analytics)),
    Weak(_ci(r"\b(?:product|produits?)\b"), Track.business_ops, (Track.business_ops, Track.design, Track.software)),
]

# Description words: specific phrases only (see the module docstring).
DESCRIPTION: dict[Track, re.Pattern[str]] = {
    Track.hardware: _ci(
        r"\b(?:silicon|ASICs?|FPGAs?|SoCs?|RTL|Verilog|VHDL|PCBs?|circuits?|schematics?|oscilloscopes?|"
        r"analog|electronics|SolidWorks|AutoCAD|mechanical design|battery cells?|hardware)\b"
    ),
    Track.ml_ai: _ci(
        r"\b(?:machine learning|deep learning|neural networks?|LLMs?|large language models?|PyTorch|TensorFlow|"
        r"model training|reinforcement learning|computer vision|NLP)\b"
    ),
    Track.software: _ci(
        r"\b(?:software engineer\w*|software development|codebase|code reviews?|APIs?|back-?end|front-?end|"
        r"full[- ]stack|microservices|distributed systems|programming)\b"
    ),
    Track.data_eng: _ci(r"\b(?:data pipelines?|ETL|data warehous\w*|Spark|Airflow|dbt)\b"),
    Track.data_science: _ci(r"\b(?:data scien\w*|statistical model\w*|A/B tests?|experimentation|causal inference)\b"),
    Track.data_analytics: _ci(r"\b(?:dashboards?|SQL|Tableau|Power BI|data analysis|Looker)\b"),
    Track.design: _ci(r"\b(?:Figma|prototyp\w*|wireframes?|usability|user research|visual design|Adobe)\b"),
}


def _description_pick(description: str, family: tuple[Track, ...]) -> tuple[Track, str] | None:
    """The track in `family` the description clearly points to, with its first hit; or None."""
    scores = []
    for track in family:
        pattern = DESCRIPTION.get(track)
        hits = pattern.findall(description) if pattern else []
        scores.append((len(hits), track, hits[0] if hits else ""))
    scores.sort(key=lambda s: -s[0])
    best, runner_up = scores[0], scores[1][0] if len(scores) > 1 else 0
    if best[0] >= MIN_DESCRIPTION_HITS and best[0] >= 2 * runner_up:
        return best[1], best[2]
    return None


def track_from_title(title: str) -> tuple[Track, str | None]:
    """The first strong rule the title matches, or (other, None)."""
    for rule in STRONG:
        m = rule.pattern.search(title)
        if m and not (rule.unless and rule.unless.search(title)):
            return rule.track, m.group(0)
    return Track.other, None


def extract_track(title: str, description: str) -> tuple[Track, str | None]:
    track, evidence = track_from_title(title)
    if evidence:
        return track, evidence
    for weak in WEAK:
        m = weak.pattern.search(title)
        if m:
            return _description_pick(description, weak.family) or (weak.default, m.group(0))
    return _description_pick(description, tuple(DESCRIPTION)) or (Track.other, None)
