// Co-op Radar Canada on Azure (ADR 0011): warehouse, public API and email alerts.
// Deploy once into an empty resource group (docs/azure.md):
//   az deployment group create -g cooprad -f cloud/infra/main.bicep -p sqlAdminLogin=<you@...> sqlAdminObjectId=<id>
// Every resource is an add-on: the public site never depends on any of it.

@description('Azure region. Canada Central keeps data in Canada.')
param location string = resourceGroup().location

@description('Short lowercase prefix for resource names.')
@maxLength(10)
param prefix string = 'cooprad'

@description('The public site, allowed to call the API from the browser (CORS) and used in email links.')
param siteUrl string = 'https://co-op-radar-canada.vercel.app'

@description('Microsoft Entra admin of the SQL server: your sign-in name (e.g. you@outlook.com).')
param sqlAdminLogin string

@description('Object ID of that admin (az ad signed-in-user show --query id -o tsv).')
param sqlAdminObjectId string

@description('Where Communication Services stores email data.')
param emailDataLocation string = 'Canada'

@description('Use the Azure SQL Database free offer. Set false where the region does not offer it: the database is then Basic (5 DTU, 2 GB), about $5 a month.')
param sqlFreeOffer bool = true

var suffix = uniqueString(resourceGroup().id)
var storageName = take('${prefix}${suffix}', 24)
var appName = '${prefix}-api-${suffix}'
var sqlServerName = '${prefix}-sql-${suffix}'
var sqlDatabaseName = 'radar'

// --- Storage: function deployment package and the subscribers table -------------------------------

resource storage 'Microsoft.Storage/storageAccounts@2023-05-01' = {
  name: storageName
  location: location
  sku: { name: 'Standard_LRS' }
  kind: 'StorageV2'
  properties: {
    minimumTlsVersion: 'TLS1_2'
    allowBlobPublicAccess: false
    allowSharedKeyAccess: false // managed identity only
    supportsHttpsTrafficOnly: true
  }
}

resource blobService 'Microsoft.Storage/storageAccounts/blobServices@2023-05-01' = {
  parent: storage
  name: 'default'
}

resource deployments 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-05-01' = {
  parent: blobService
  name: 'deployments'
}

// --- Logs: without Application Insights a failing timer is invisible on Flex Consumption ---------

resource logs 'Microsoft.OperationalInsights/workspaces@2023-09-01' = {
  name: '${prefix}-logs-${suffix}'
  location: location
  properties: {
    sku: { name: 'PerGB2018' }
    retentionInDays: 30
    workspaceCapping: { dailyQuotaGb: json('0.1') } // stays inside the free ingestion allowance
  }
}

resource insights 'Microsoft.Insights/components@2020-02-02' = {
  name: '${prefix}-insights-${suffix}'
  location: location
  kind: 'web'
  properties: {
    Application_Type: 'web'
    WorkspaceResourceId: logs.id
  }
}

// --- Function App on Flex Consumption --------------------------------------------------------------

resource plan 'Microsoft.Web/serverfarms@2024-04-01' = {
  name: '${prefix}-plan-${suffix}'
  location: location
  kind: 'functionapp'
  sku: { name: 'FC1', tier: 'FlexConsumption' }
  properties: { reserved: true }
}

resource app 'Microsoft.Web/sites@2024-04-01' = {
  name: appName
  location: location
  kind: 'functionapp,linux'
  identity: { type: 'SystemAssigned' }
  properties: {
    serverFarmId: plan.id
    httpsOnly: true
    siteConfig: {
      minTlsVersion: '1.2'
      cors: { allowedOrigins: [ siteUrl ] }
    }
    functionAppConfig: {
      deployment: {
        storage: {
          type: 'blobContainer'
          value: '${storage.properties.primaryEndpoints.blob}deployments'
          authentication: { type: 'SystemAssignedIdentity' }
        }
      }
      scaleAndConcurrency: { maximumInstanceCount: 40, instanceMemoryMB: 2048 }
      runtime: { name: 'python', version: '3.12' }
    }
  }
}

// --- Azure SQL: the warehouse, on the free offer ---------------------------------------------------

resource sqlServer 'Microsoft.Sql/servers@2023-08-01-preview' = {
  name: sqlServerName
  location: location
  properties: {
    minimalTlsVersion: '1.2'
    publicNetworkAccess: 'Enabled'
    administrators: {
      administratorType: 'ActiveDirectory'
      login: sqlAdminLogin
      sid: sqlAdminObjectId
      tenantId: subscription().tenantId
      principalType: 'User'
      azureADOnlyAuthentication: true // no SQL passwords exist
    }
  }
}

// Lets Azure-hosted callers in: the Function App and GitHub-hosted runners. Sign-in is still Entra-only.
resource allowAzure 'Microsoft.Sql/servers/firewallRules@2023-08-01-preview' = {
  parent: sqlServer
  name: 'AllowAllWindowsAzureIps'
  properties: { startIpAddress: '0.0.0.0', endIpAddress: '0.0.0.0' }
}

resource sqlDatabase 'Microsoft.Sql/servers/databases@2023-08-01-preview' = {
  parent: sqlServer
  name: sqlDatabaseName
  location: location
  sku: sqlFreeOffer
    ? { name: 'GP_S_Gen5_2', tier: 'GeneralPurpose', family: 'Gen5', capacity: 2 }
    : { name: 'Basic', tier: 'Basic' }
  properties: sqlFreeOffer
    ? {
        useFreeLimit: true // the Azure SQL Database free offer
        freeLimitExhaustionBehavior: 'AutoPause' // never bill: pause until next month instead
        autoPauseDelay: 60
        minCapacity: json('0.5')
        maxSizeBytes: 34359738368 // 32 GB, the free offer's limit
      }
    : {
        maxSizeBytes: 2147483648 // 2 GB, the Basic limit
      }
}

// --- Email: Communication Services with an Azure-managed sending domain ----------------------------

resource emailService 'Microsoft.Communication/emailServices@2023-04-01' = {
  name: '${prefix}-email-${suffix}'
  location: 'global'
  properties: { dataLocation: emailDataLocation }
}

resource emailDomain 'Microsoft.Communication/emailServices/domains@2023-04-01' = {
  parent: emailService
  name: 'AzureManagedDomain'
  location: 'global'
  properties: {
    domainManagement: 'AzureManaged'
    userEngagementTracking: 'Disabled' // no open or click tracking
  }
}

resource communication 'Microsoft.Communication/communicationServices@2023-04-01' = {
  name: '${prefix}-acs-${suffix}'
  location: 'global'
  properties: {
    dataLocation: emailDataLocation
    linkedDomains: [ emailDomain.id ]
  }
}

// --- What the Function App's identity may do ------------------------------------------------------

var roles = {
  storageBlobDataOwner: 'b7e6dc6d-f1e8-4753-8033-0f276bb0955b'
  storageTableDataContributor: '0a9a7e1f-b9d0-4cc4-a60d-0319b160aaa3'
  storageQueueDataContributor: '974c5e8b-45b9-4653-ba55-5f855dd0fb88'
  contributor: 'b24988ac-6180-42a0-ab88-20f7382dd24c'
}

resource blobRole 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: storage
  name: guid(storage.id, app.id, roles.storageBlobDataOwner)
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.storageBlobDataOwner)
    principalId: app.identity.principalId
    principalType: 'ServicePrincipal'
  }
}

resource tableRole 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: storage
  name: guid(storage.id, app.id, roles.storageTableDataContributor)
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.storageTableDataContributor)
    principalId: app.identity.principalId
    principalType: 'ServicePrincipal'
  }
}

resource queueRole 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: storage
  name: guid(storage.id, app.id, roles.storageQueueDataContributor)
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.storageQueueDataContributor)
    principalId: app.identity.principalId
    principalType: 'ServicePrincipal'
  }
}

resource emailRole 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: communication
  name: guid(communication.id, app.id, roles.contributor)
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.contributor)
    principalId: app.identity.principalId
    principalType: 'ServicePrincipal'
  }
}

// Settings live in their own resource so they can use the app's own host name. This resource replaces
// all app settings on every deployment: add new settings here, not in the portal.
resource appSettings 'Microsoft.Web/sites/config@2024-04-01' = {
  parent: app
  name: 'appsettings'
  properties: {
    AzureWebJobsStorage__accountName: storage.name
    APPLICATIONINSIGHTS_CONNECTION_STRING: insights.properties.ConnectionString
    SITE_URL: siteUrl
    API_URL: 'https://${app.properties.defaultHostName}/api'
    SQL_SERVER: sqlServer.properties.fullyQualifiedDomainName
    SQL_DATABASE: sqlDatabaseName
    TABLES_ACCOUNT_URL: storage.properties.primaryEndpoints.table
    ACS_ENDPOINT: 'https://${communication.properties.hostName}'
    EMAIL_SENDER: 'DoNotReply@${emailDomain.properties.mailFromSenderDomain}'
  }
}

output functionAppName string = app.name
output apiUrl string = 'https://${app.properties.defaultHostName}/api'
output sqlServer string = sqlServer.properties.fullyQualifiedDomainName
output sqlDatabase string = sqlDatabaseName
output functionPrincipalName string = app.name
