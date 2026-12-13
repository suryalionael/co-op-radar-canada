# Azure: warehouse, API and email alerts

What it is and why: [ADR 0011](decisions/0011-azure-warehouse-api-alerts.md). The site never depends on
any of this. Until the steps below are done, every Azure step in the workflows skips itself.

```
Daily Action ─► data/processed ─► site JSON ─► Vercel            (unchanged, $0)
             └─► warehouse job ─► Azure SQL ◄─ Function App ─► /api/postings, /api/companies, /api/stats
                                                    └─► subscribe, confirm, unsubscribe, 14:00 UTC digest ─► email
```

## One-time setup (about 20 minutes)

Everything runs in [Azure Cloud Shell](https://shell.azure.com) (Bash), signed in with your Azure for
Students account. Nothing here creates a password or a secret.

**1. Get the code and create a resource group.**

```bash
git clone https://github.com/suryalionael/co-op-radar-canada && cd co-op-radar-canada
for p in Microsoft.Web Microsoft.Sql Microsoft.Storage Microsoft.Communication; do az provider register -n $p; done
az group create -n cooprad -l canadacentral
```

Azure for Students allows only a few regions, and they differ by account: list yours with
`az policy assignment list --disable-scope-strict-match --query "[].parameters"`. The SQL free offer is
not available everywhere either. If the deployment in step 2 fails on the database ("not accepting
creation of new ... SQL Database servers" or "Provisioning of free limit database is not supported"),
delete the group, create it in another allowed region that has Flex Consumption
(`az functionapp list-flexconsumption-locations`), and if no allowed region has the free offer, add
`sqlFreeOffer=false` to step 2's parameters: the database is then Basic, about $5 a month.

The live deployment is in `belgiumcentral` with `sqlFreeOffer=false`: in December 2026 Canada Central,
North Central US and Norway East had no SQL capacity, and Denmark East and Belgium Central had no free
offer.

**2. Deploy everything.**

```bash
az deployment group create -g cooprad -f cloud/infra/main.bicep \
  -p sqlAdminLogin="$(az ad signed-in-user show --query userPrincipalName -o tsv)" \
     sqlAdminObjectId="$(az ad signed-in-user show --query id -o tsv)" \
  --query properties.outputs
```

Keep the printed outputs: `functionAppName`, `apiUrl`, `sqlServer`, `sqlDatabase`.

**3. Let GitHub Actions sign in (OpenID Connect, no secret).**

GitHub signs in as a user-assigned managed identity. It lives in the resource group, so it needs no
directory rights (school tenants such as Seneca's do not let students register apps).

```bash
APP_ID=$(az identity create -g cooprad -n cooprad-github --query clientId -o tsv)
az identity federated-credential create -g cooprad --identity-name cooprad-github -n main \
  --issuer https://token.actions.githubusercontent.com \
  --subject repo:suryalionael/co-op-radar-canada:ref:refs/heads/main \
  --audiences api://AzureADTokenExchange
# Deploy rights on the Function App. The warehouse load signs in to SQL as its own database user
# (step 4).
az role assignment create --assignee-principal-type ServicePrincipal \
  --assignee-object-id "$(az identity show -g cooprad -n cooprad-github --query principalId -o tsv)" \
  --role "Website Contributor" \
  --scope "$(az functionapp show -g cooprad -n <functionAppName> --query id -o tsv)"
# Firewall rights on the SQL server only. Some GitHub runners are outside Azure, so the warehouse job
# adds a rule for its own IP before the load and deletes it after.
az role assignment create --assignee-principal-type ServicePrincipal \
  --assignee-object-id "$(az identity show -g cooprad -n cooprad-github --query principalId -o tsv)" \
  --role "SQL Server Contributor" \
  --scope "$(az sql server show -g cooprad -n <sqlServerName> --query id -o tsv)"
echo "AZURE_CLIENT_ID=$APP_ID"
echo "AZURE_TENANT_ID=$(az account show --query tenantId -o tsv)"
echo "AZURE_SUBSCRIPTION_ID=$(az account show --query id -o tsv)"
```

**4. Give the two identities their database rights.** In the portal, open the SQL database `radar`,
then **Query editor**, sign in, paste [`cloud/sql/permissions.sql`](../cloud/sql/permissions.sql) with
`<functionAppName>` replaced, and run it. Or from Cloud Shell, with Microsoft's
[go-sqlcmd](https://github.com/microsoft/go-sqlcmd/releases):
`sqlcmd -S <sqlServer> -d radar --authentication-method ActiveDirectoryAzCli -b -i perm.sql`.

**5. Set the repository variables** (GitHub: Settings, Secrets and variables, Actions, **Variables**):

| Name | Value |
|---|---|
| `AZURE_CLIENT_ID`, `AZURE_TENANT_ID`, `AZURE_SUBSCRIPTION_ID` | printed in step 3 |
| `AZURE_SQL_SERVER` | `sqlServer` from step 2 |
| `AZURE_SQL_DATABASE` | `radar` |
| `AZURE_FUNCTIONAPP_NAME` | `functionAppName` from step 2 |

**6. Deploy the Function App.** Actions, **Deploy Azure Functions**, Run workflow. Then run **Daily**
once by hand so the `warehouse` job fills the database.

**7. Check it.** Open `<apiUrl>/stats` and `<apiUrl>/postings?term=Summer%202027&province=ON` in a browser.

**8. Turn on alerts on the site.** In Vercel: Project, Settings, Environment Variables, add
`NEXT_PUBLIC_ALERTS_API` = `apiUrl` (ends in `/api`) for Production, then redeploy. The nav gains an
**Alerts** link and the board gains "Email me new matches".

**9. Watch the credit.** Portal, Cost Management, Budgets: add a $10 monthly budget with an email alert.
Expected spend is a few cents a month.

## When something breaks

- **The `warehouse` job fails:** the site is unaffected. Read the job log; `load-warehouse` prints the
  error. A firewall error ("Client with IP address ... is not allowed") with the warning "Could not
  open the SQL firewall" means the GitHub identity lacks SQL Server Contributor on the server (step 3).
- **No emails arrive:** Application Insights, Failures (or Logs). The Azure-managed sending domain allows
  only a few emails an hour, so digests go out in hourly batches of 8 from 14:05 UTC, and the sign-up
  form caps confirmation emails at 5 an hour across everyone. A custom sending domain raises the limit.
- **Settings added in the portal vanish:** redeploying the Bicep replaces all app settings. Put new ones
  in `cloud/infra/main.bicep`.
- **The credit ran out:** the subscription is disabled, the API and alerts stop, the site carries on.
  Remove `NEXT_PUBLIC_ALERTS_API` in Vercel so the form disappears.

## Running it locally

`pip install -e ".[dev,azure]"`, `az login`, then with `AZURE_SQL_SERVER` and `AZURE_SQL_DATABASE` set:
`python -m pipeline.cli load-warehouse`. The alert and API logic is tested without Azure:
`pytest tests/cloud`.
