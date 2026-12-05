# Azure warehouse, API and alerts: build plan

Spec: `docs/superpowers/specs/2026-12-05-azure-warehouse-api-alerts-design.md`. Each task ends with
`ruff`, `mypy`, `pytest` green and its own commit. Commits are authored by Lio, with no Claude lines.

1. **Warehouse loader.** `pipeline/warehouse.py`: `warehouse_tables(processed, companies_csv) -> dict[str, list[dict]]`
   (pure, tested: every posting with its fields, companies, program pages and changes, JSON-safe values),
   `SCHEMA` SQL in `cloud/sql/schema.sql`, `load(tables, connect)` doing delete + insert per table in one
   transaction (tested with a fake connection that records statements). CLI `load-warehouse`.
   Optional dependency group `azure` (`pyodbc`, `azure-identity`).
2. **Function core.** `cloud/functions/cooprad/`: `alerts.py` (email check, filter normalising, token,
   matching, digest text and HTML), `store.py` (`SubscriberStore` protocol, `MemoryStore`, `TableStore`),
   `mailer.py` (`Mailer` protocol, `FakeMailer`, `AcsMailer`), `queries.py` (parameterised SQL for the
   API and the digest). Tests in `tests/cloud/`.
3. **Function triggers.** `cloud/functions/function_app.py`, `host.json`, `requirements.txt`.
4. **Infrastructure.** `cloud/infra/main.bicep`; CI job `az bicep build`.
5. **Workflows.** `warehouse` job in `daily.yml`; `azure.yml` deploys the Function App with OIDC.
6. **Site.** `/alerts/` form and result pages; board link; hidden without `NEXT_PUBLIC_ALERTS_API`.
7. **Docs.** `docs/azure.md` (setup commands), ADR 0011, README, `cloud/sql/permissions.sql`.
