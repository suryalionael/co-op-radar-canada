"""Skills a posting names, from the dictionary the site also uses (site/lib/skills.json).

Each skill has a name and an `exact` pattern, an `any_case` pattern, or both:

- everyday words match only as written, so "excel in a team" and "react quickly" don't count, and other
  names match in any capitals ("Github", "javascript");
- R, C and Go match only inside a list ("Python, R, SQL", "C/C++") or with their own words;
- a skill that is also the employer's name ("Snowflake" at Snowflake) is not counted.

The browser runs the same patterns on a student's resume (site/lib/skills.ts), so they must mean the
same in Python and JavaScript: no inline flags, and re.ASCII so that \\b and \\w agree. Both test suites
run tests/fixtures/skill_cases.json. A skill missing from the list is not found, never guessed.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

DICTIONARY = Path(__file__).resolve().parents[2] / "site" / "lib" / "skills.json"
SKILLS: list[dict[str, str]] = json.loads(DICTIONARY.read_text(encoding="utf-8"))

_FLAGS = {"exact": re.ASCII, "any_case": re.ASCII | re.IGNORECASE}
_COMPILED = [(s["name"], [re.compile(s[key], flags) for key, flags in _FLAGS.items() if key in s]) for s in SKILLS]
_SPACES = re.compile(r"\s+")


def extract_skills(title: str, description: str, employer: str = "") -> list[str]:
    """Names of the skills the posting names, in dictionary order."""
    text = _SPACES.sub(" ", f"{title}\n{description}").strip()
    own = employer.casefold().replace(" ", "")
    return [name for name, patterns in _COMPILED if name.casefold() != own and any(p.search(text) for p in patterns)]
