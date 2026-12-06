# 0011: An Azure warehouse, public API and email alerts, as an add-on

- **Status:** Accepted
- **Date:** 2026-12-05
- **Deciders:** Lionael Surya

## Context

Lio has Azure for Students: $100 of credit a year, renewable while a student, disabled when it runs
out or he graduates. Students asked for alerts, which a static site can't send. And a cloud data
pipeline (ingestion, warehouse, API) is what data-role interviews ask about.

The site runs for $0 on GitHub Actions and Vercel and must keep doing so.

## Decision

Add, alongside the existing pipeline (design: `docs/superpowers/specs/2026-12-05-azure-warehouse-api-alerts-design.md`):

- **Warehouse:** Azure SQL Database on the free offer, auto-pausing instead of billing. A `warehouse`
  job after each daily run replaces its tables from `data/processed` in one transaction.
- **API:** an Azure Function App (Flex Consumption) serving read-only `/api/postings`, `/api/companies`
  and `/api/stats` from the warehouse.
- **Email alerts:** the same Function App takes subscriptions (double opt-in), stores them in Table
  Storage, and emails a daily digest through Azure Communication Services.

Infrastructure is code (`cloud/infra/main.bicep`). GitHub signs in with OpenID Connect and the Function
App with its managed identity, so no password or key exists anywhere.

Rejected: moving the whole pipeline to Azure Functions. It would make the site stop when the credit
does and rewrite working code.

## Consequences

- If Azure stops, the API and alerts stop and the site carries on. The alerts form is shown only when
  `NEXT_PUBLIC_ALERTS_API` is set in Vercel.
- Email addresses are personal data. Only the address, filters and four timestamps are stored;
  unsubscribing deletes the row; emails carry no tracking. Canada's anti-spam law (CASL) is met by
  double opt-in, sender identification and a one-click unsubscribe in every email.
- The warehouse holds every posting, open and closed, with its extracted fields, so trend questions
  (postings per week, by term, by province) are one SQL query away.
