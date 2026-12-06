-- Run once, as the SQL server's Microsoft Entra admin, in the Azure portal:
-- SQL database "radar" -> Query editor -> sign in -> paste -> Run. See docs/azure.md, step 4.
-- Replace the two names in square brackets first.

-- GitHub Actions' identity (the managed identity from step 3): creates the tables and reloads them daily.
CREATE USER [cooprad-github] FROM EXTERNAL PROVIDER;
ALTER ROLE db_ddladmin   ADD MEMBER [cooprad-github];
ALTER ROLE db_datareader ADD MEMBER [cooprad-github];
ALTER ROLE db_datawriter ADD MEMBER [cooprad-github];

-- The Function App's managed identity (its name is the deployment output functionAppName): read only.
CREATE USER [<functionAppName>] FROM EXTERNAL PROVIDER;
ALTER ROLE db_datareader ADD MEMBER [<functionAppName>];
