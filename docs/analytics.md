# Analytics fields

What the analytics fields in `postings.json` and `stats.json` mean and how they are computed. Every
figure comes from what postings state; nothing is estimated from other postings.

## Which postings

`stats.json` counts every Canadian student posting ever seen at a company shown on the site, open or
closed, since `since`. A student posting is one whose structured job type or title says co-op,
intern or student (`pipeline/extract/role_type.py`). A title with a senior word (VP, director,
manager, senior, lead, head of, principal, staff, chief) also needs a student word that is not part
of a program name, so "VP, Co-op Marketing" and "Director, Student Programs" are not counted.

## Posting fields

| Field | Meaning |
|---|---|
| `track` | Role family, from the title (`pipeline/extract/track.py`). The description only breaks a tie between the tracks a generic title word allows ("Engineer": software, hardware, ML or data engineering), and only with 3+ specific hits at twice the runner-up. Tracks: software, data_science, data_analytics, data_eng, ml_ai, business_ops, design, hardware, other. |
| `term_status` | `stated`, `inferred`, `ambiguous` (Spring) or `not_stated`. `inferred` means the posting names a season with no year ("Summer Co-op"); the term is the next one of that season after the day the posting was last seen open. |
| `term_year` | Year of the first term, or a year the posting gives with no season ("Intern 2027"). Such a year adds no term. |
| `flag_term_in_past` | The term had started before the processing day (from `term_start`, or every named term's first day), or every stated term had ended before the posting date. |
| `skills` | Canonical names from a 99-skill dictionary (`pipeline/extract/skills.py`), matched on whole words in the title and description. |

Years before 2026 are ignored by the term extractor.

## stats.json keys added for analytics

| Key | Meaning |
|---|---|
| `weekly_by_track` | New postings per week (Monday) and track. The day each board was first read is left out: it holds that board's backlog, not new postings. |
| `pay_hourly_distribution` | Per track and `all`: n, min, p25, median, p75, max of the hourly-normalised wage midpoint. Hourly pay as stated; weekly ÷ 40; monthly × 12 ÷ 2,080; yearly ÷ 2,080. US-dollar pay is left out. Quartiles need 5 postings, otherwise only n, min and max are given. |
| `stated_share` | Share of postings that state a term (`term`), have an inferred term (`term_inferred`), state a length, and state pay. |
| `remote` | Count by remote mode: onsite, hybrid, remote, unknown. |
| `durations` | Count by how a posting states its length: `4`, `4|8` (either), `4-16` (a range), `not_stated`. |
| `work_auth_not_stated` | Postings with no work-authorisation requirement found (`work_auth` counts the rest). |
| `top_employers`, `top_employers_share` | The 20 employers with the most postings, each with its share, and their combined share. |
| `skills`, `skills_by_track` | Top skills overall, and the top 15 per track with the share of that track's postings naming each. |

The keys that existed before (`weekly`, `pay_by_track`, `lengths`, `top_companies`, ...) keep their
meaning. `pay_by_track` still uses hourly-stated pay only.
