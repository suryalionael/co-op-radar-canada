"""Skills named in a posting: a curated dictionary matched on whole words.

Each skill has a canonical name and the spellings that count for it ("Power BI",
"PowerBI"; "scikit-learn", "sklearn"). The title and description are searched; a
skill counts once per posting however often it appears.

Short or everyday names match only where they can't be anything else:

- R, C, Go: in capitals, inside a list ("Python, R, SQL", "C/C++", "(Go)") or with
  their own words ("R programming", "Golang").
- Excel, React, Spark, SAS, Git, Swift, Rust, Unity: in capitals only, so "excel in a
  team", "react quickly" and "a spark of curiosity" don't count. "Excel at" doesn't either.
- A skill that is also the employer's name ("Snowflake" at Snowflake, "Databricks" at
  Databricks) is not counted: the posting is naming the company.

The list is small on purpose (about 85 skills): what students search for, not every
library. A skill missing from it is "not found", never guessed.
"""

from __future__ import annotations

import re

_LIST_BEFORE = r"(?:(?<=[,/(;:])|(?<=[,/(;:]\s)|(?<=\band\s)|(?<=\bor\s)|(?<=\bin\s))"
_LIST_AFTER = r"(?=\s*(?:[,/);]|and\b|or\b|$))"

# (canonical name, pattern). Case-insensitive parts are marked (?i:...); the rest match as written.
SKILLS: list[tuple[str, str]] = [
    # Data and analytics
    ("SQL", r"\b(?:SQL|MySQL|PostgreSQL|Postgres|T-SQL|PL/SQL|SQL Server)\b"),
    ("Excel", r"\b(?:MS |Microsoft )?Excel\b(?!\s+(?:at|in)\b)"),
    ("Google Sheets", r"\bGoogle Sheets\b"),
    ("Power BI", r"\bPower ?BI\b"),
    ("Tableau", r"\bTableau\b"),
    ("Looker", r"\bLooker(?: Studio)?\b"),
    ("dbt", r"\bdbt\b"),
    ("Spark", r"\b(?:Apache Spark|PySpark|Spark)\b"),
    ("Databricks", r"\bDatabricks\b"),
    ("Snowflake", r"\bSnowflake\b"),
    ("BigQuery", r"\bBigQuery\b"),
    ("Redshift", r"\bRedshift\b"),
    ("Airflow", r"\b(?:Apache )?Airflow\b"),
    ("Kafka", r"\b(?:Apache )?Kafka\b"),
    ("ETL", r"\b(?:ETL|ELT)\b"),
    ("pandas", r"\b[Pp]andas\b"),
    ("NumPy", r"\b[Nn]um[Pp]y\b"),
    ("R", rf"{_LIST_BEFORE}R{_LIST_AFTER}|\bR (?:programming|language)\b|\bRStudio\b"),
    ("SAS", r"\bSAS\b"),
    ("SPSS", r"\bSPSS\b"),
    ("Stata", r"\bStata\b"),
    ("MATLAB", r"\bMATLAB\b|\bMatlab\b"),
    ("VBA", r"\bVBA\b"),
    ("Alteryx", r"\bAlteryx\b"),
    ("statistics", r"(?i:\bstatistic(?:s|al)\b)"),
    ("A/B testing", r"(?i:\bA/B[- ]?test(?:s|ing)?\b|\bsplit[- ]test(?:s|ing)\b)"),
    ("data visualization", r"(?i:\bdata visuali[sz]ation\b)"),
    ("data modeling", r"(?i:\bdata model(?:l)?ing\b)"),
    ("Google Analytics", r"\bGoogle Analytics\b|\bGA4\b"),
    # Machine learning and AI
    ("machine learning", r"(?i:\bmachine learning\b)"),
    ("deep learning", r"(?i:\bdeep learning\b)"),
    ("LLM", r"\bLLMs?\b|(?i:\blarge language models?\b)"),
    ("generative AI", r"(?i:\bgenerative AI\b)|\bGenAI\b"),
    ("NLP", r"\bNLP\b|(?i:\bnatural language processing\b)"),
    ("computer vision", r"(?i:\bcomputer vision\b)"),
    ("scikit-learn", r"(?i:\bscikit-learn\b|\bsklearn\b)"),
    ("PyTorch", r"(?i:\bPyTorch\b)"),
    ("TensorFlow", r"(?i:\bTensorFlow\b)"),
    ("Keras", r"\bKeras\b"),
    ("Hugging Face", r"(?i:\bHugging ?Face\b)"),
    ("RAG", r"\bRAG\b|(?i:\bretrieval[- ]augmented generation\b)"),
    # Programming languages
    ("Python", r"(?i:\bPython\b)"),
    ("Java", r"\bJava\b"),
    ("JavaScript", r"\bJavaScript\b|\bJS\b"),
    ("TypeScript", r"\bTypeScript\b"),
    ("C++", r"(?<![\w+])C\+\+(?!\w)|\bCpp\b"),
    ("C#", r"(?<![\w#])C#(?!\w)"),
    ("C", rf"{_LIST_BEFORE}C{_LIST_AFTER}(?!\+|#)|\bC programming\b|\bEmbedded C\b|\bC/C\+\+"),
    ("Go", rf"\bGolang\b|{_LIST_BEFORE}Go{_LIST_AFTER}|\bGo (?:programming|language)\b"),
    ("Rust", r"\bRust\b"),
    ("Kotlin", r"\bKotlin\b"),
    ("Swift", r"\bSwift(?:UI)?\b"),
    ("Ruby", r"\bRuby(?: on Rails)?\b|\bRails\b"),
    ("PHP", r"\bPHP\b"),
    ("Scala", r"\bScala\b"),
    ("Bash", r"\bBash\b|(?i:\bshell scripting\b)"),
    ("HTML/CSS", r"\bHTML5?\b|\bCSS3?\b"),
    # Frameworks and web
    ("React", r"\bReact(?:\.js|JS)?\b(?! Native)"),
    ("React Native", r"\bReact Native\b"),
    ("Angular", r"\bAngular(?:JS)?\b"),
    ("Vue", r"\bVue(?:\.js)?\b"),
    ("Node.js", r"\bNode(?:\.js|JS)\b"),
    ("Next.js", r"\bNext\.js\b"),
    ("Django", r"\bDjango\b"),
    ("Flask", r"\bFlask\b"),
    ("FastAPI", r"\bFastAPI\b"),
    ("Spring", r"\bSpring Boot\b|\bSpring Framework\b"),
    (".NET", r"(?<!\w)\.NET\b|\bASP\.NET\b"),
    ("GraphQL", r"\bGraphQL\b"),
    ("REST APIs", r"\bREST(?:ful)?(?: APIs?| services)?\b(?=\W)"),
    # Cloud, infrastructure and tools
    ("AWS", r"\bAWS\b|\bAmazon Web Services\b"),
    ("Azure", r"\b(?:Microsoft )?Azure\b"),
    ("GCP", r"\bGCP\b|\bGoogle Cloud(?: Platform)?\b"),
    ("Docker", r"\bDocker\b"),
    ("Kubernetes", r"\bKubernetes\b|\bK8s\b|\bk8s\b"),
    ("Terraform", r"\bTerraform\b"),
    ("CI/CD", r"\bCI/CD\b|\bCI ?& ?CD\b"),
    ("Linux", r"\bLinux\b"),
    ("Git", r"\bGit(?:Hub|Lab)?\b"),
    ("MongoDB", r"\bMongo(?:DB)?\b"),
    ("Redis", r"\bRedis\b"),
    ("Jira", r"\bJira\b|\bJIRA\b"),
    ("Agile", r"\bAgile\b|\bScrum\b"),
    # Hardware
    ("Verilog", r"\b(?:System)?Verilog\b"),
    ("VHDL", r"\bVHDL\b"),
    ("FPGA", r"\bFPGAs?\b"),
    ("PCB design", r"\bPCBs?\b"),
    ("SolidWorks", r"(?i:\bSolidWorks\b)"),
    ("AutoCAD", r"\bAutoCAD\b"),
    ("LabVIEW", r"\bLabVIEW\b"),
    ("PLC", r"\bPLCs?\b"),
    # Design
    ("Figma", r"\bFigma\b"),
    ("Adobe Creative Suite", r"\bAdobe (?:Creative (?:Suite|Cloud)|Photoshop|Illustrator|InDesign|XD)\b"),
    ("Unity", r"\bUnity(?:3D)?\b(?= (?:engine|3D|game|developer|C#)|,|/|\))"),
    ("Unreal Engine", r"\bUnreal(?: Engine)?\b"),
    # Business
    ("Salesforce", r"\bSalesforce\b"),
    ("HubSpot", r"\bHubSpot\b"),
    ("SEO", r"\bSEO\b"),
    ("PowerPoint", r"\bPowerPoint\b"),
]

_COMPILED = [(name, re.compile(pattern)) for name, pattern in SKILLS]


def extract_skills(title: str, description: str, employer: str = "") -> list[str]:
    """Canonical names of the skills the posting names, in dictionary order."""
    text = f"{title}\n{description}"
    own = employer.casefold().replace(" ", "")
    return [name for name, pattern in _COMPILED if pattern.search(text) and name.casefold() != own]
