targetScope = 'subscription'

@minLength(1)
@maxLength(64)
param environmentName string

@minLength(1)
param location string

param sessionId string
param deployedBy string
param createdAt string

param resourceGroupName string = 'rg-ai-logistics-demo'
param containerAppName string = 'ca-ai-logistics-demo'
param containerAppsEnvironmentName string = 'cae-ai-logistics-demo'
param workspaceName string = 'log-ai-logistics-demo'

@description('The tested release. Update this allowlist only after the replacement image passes publication checks.')
@allowed([
  'ghcr.io/charan1010/ai-logistics-assistant@sha256:7a4214ec0da606760f156d9b8deea3ef7917906a0f1891ae92fa20d03f4265b9'
  'ghcr.io/charan1010/ai-logistics-assistant@sha256:b121999202659a1c025b193027a6b5207cfb41a14f6e7e692d04f9a8b3035361'
])
param containerImage string = 'ghcr.io/charan1010/ai-logistics-assistant@sha256:b121999202659a1c025b193027a6b5207cfb41a14f6e7e692d04f9a8b3035361'

@description('Keep false for the first deployment. Enable only after the auth configuration and Entra redirect URI are verified.')
param enablePublicIngress bool = false

@description('Application (client) ID of the single-tenant Entra app registration.')
@minLength(36)
@maxLength(36)
param entraClientId string

@description('Object ID of the permitted user in this subscription tenant, not the app registration object ID.')
@minLength(36)
@maxLength(36)
param ownerObjectId string

@secure()
@minLength(1)
param entraClientSecret string

@secure()
@minLength(1)
param groqApiKey string

@description('Leave empty only when anonymous pulling of the pinned GHCR image has been verified.')
param ghcrUsername string = ''

@secure()
param ghcrPullToken string = ''

var tags = {
  application: 'ai-logistics-assistant'
  environment: environmentName
  purpose: 'learning'
  'data-classification': 'synthetic-disposable'
  'app-onboard-skill': 'true'
  'app-onboard-session-id': sessionId
  'created-at': createdAt
  'deployed-by': deployedBy
}

resource resourceGroup 'Microsoft.Resources/resourceGroups@2024-03-01' = {
  name: resourceGroupName
  location: location
  tags: tags
}

module app './modules/app.bicep' = {
  name: 'ai-logistics-resources'
  scope: resourceGroup
  params: {
    location: location
    tags: tags
    containerAppName: containerAppName
    environmentName: containerAppsEnvironmentName
    workspaceName: workspaceName
    containerImage: containerImage
    enablePublicIngress: enablePublicIngress
    tenantId: tenant().tenantId
    entraClientId: entraClientId
    ownerObjectId: ownerObjectId
    entraClientSecret: entraClientSecret
    groqApiKey: groqApiKey
    ghcrUsername: ghcrUsername
    ghcrPullToken: ghcrPullToken
  }
}

output containerAppUrl string = app.outputs.appUrl
output entraRedirectUri string = app.outputs.entraRedirectUri
output publicIngressEnabled bool = enablePublicIngress
output deployedImage string = containerImage
