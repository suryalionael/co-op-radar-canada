# Azure: warehouse, public API and email alerts

Status: approved by Lio ("B and C", "plan and execute right away") · 2026-12-05

## Why

- **For students (C):** email alerts. A student subscribes to a search ("Summer 2027 · Ontario · 4 months")
  and gets one email when new matching postings appear. A static site can't do this.
- **For Lio's portfolio (B):** a cloud data pipeline a data-role interviewer recognises: the daily
  ingestion loads a SQL warehouse on Azure, and a small API serves it.
- **Use the Azure for Students credit** ($100 a year, renewable while a student).

## Non-negotiables

- **The site never depends on Azure.** GitHub Actions and Vercel stay the production path. If the
  credit ends, the warehouse, API and alerts stop; the job board keeps updating. The alerts form only
  shows when its API address is configured.
- **No secrets in the repo.** GitHub reaches Azure through OpenID Connect (federated credentials), the
  Function App reaches Storage, SQL and email through its managed identity.
- **Email law (CASL).** Double opt-in (nothing is sent until the confirmation link is clicked), an
  unsubscribe link in every email that works in one click, sender identified with a contact link.
  Store only the email address, the chosen filters and timestamps. Unsubscribing deletes the row.
- **Public, permitted sources only**, unchanged: the API serves what the pipeline already collected.

## Approaches considered

- **A. Move the whole pipeline to Azure Functions.** Biggest cloud story, but the site would stop when
  the credit does, and it rewrites working code. Rejected.
- **B + C on Azure, alongside the existing pipeline (chosen).**
- **C only.** Helps students, little data-engineering story. Folded into the chosen option.

## Design

**Resources** (`cloud/infra/main.bicep`, one resource group, region a parameter, default Canada Central):

| Resource | Use | Cost on the student offer |
|---|---|---|
| Azure SQL Database, free offer (`useFreeLimit`, auto-pause when the free amount is used) | Warehouse | $0 |
| Function App, Flex Consumption, Python 3.12 | API, alerts, daily digest | free monthly grant |
| Storage account | Function deployment package, `subscribers` table | cents |
| Communication Services + Email, Azure-managed domain | Confirmation and digest emails | ~$0.00025 an email |

**Warehouse (B).** A new `load-warehouse` command (`pipeline/warehouse.py`) reads `data/processed/*.parquet`
and `config/companies.csv` and replaces the warehouse tables in one transaction: `companies`, `postings`
(every posting, open and closed, with its extracted fields), `program_pages`, `program_changes`,
`load_runs`. Views: `v_open_student_postings`, `v_weekly_new_postings`. A `warehouse` job in `daily.yml`
runs it after the main job, only when the Azure variables are set, and fails on its own without
blocking the data commit.

**API (B).** `GET /api/postings` (filters `term`, `province`, `company`, `track`, `limit` ≤ 200),
`GET /api/companies`, `GET /api/stats`. Read-only SQL user, parameterised queries only, CORS for the site.

**Alerts (C).** `POST /api/subscribe` (email, filters, consent, a honeypot field) stores a pending row and
sends a confirmation email. `GET /api/confirm?token=` activates it. `GET /api/unsubscribe?token=` deletes
it. A timer at 14:00 UTC (after the daily run and deploy) emails each active subscriber the matching open
postings first seen since their last email, at most 20, linking to the job pages. Tokens are 32 random
bytes. A pending subscription expires after 7 days; the confirmation email is sent at most once an hour
per address.

**Site (C).** An `/alerts/` page with the form, plus "confirmed" and "unsubscribed" pages, and a "Get
alerts for this search" link on the board. All hidden unless `NEXT_PUBLIC_ALERTS_API` is set.

**Code layout.** `cloud/functions/` is the Function App: `function_app.py` holds thin triggers;
`cooprad/` holds the logic (validation, filter matching, digest, SQL text, storage and mailer
interfaces), which is unit-tested without Azure SDKs. `cloud/sql/` holds the schema and one-time
permission script. `.github/workflows/azure.yml` deploys the Function App; CI builds the Bicep.

## Left for Lio (one-time, documented in `docs/azure.md`)

Create the resource group and deploy the Bicep from Cloud Shell, run the SQL permission script in the
portal query editor, create the GitHub federated credential, and set the repository variables.
