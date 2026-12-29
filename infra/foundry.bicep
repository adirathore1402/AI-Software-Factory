param location string
param workloadName string
param githubSubjects array
param deployerPrincipalId string
param tags object

// Built-in "Foundry User" role: can use and update agents, cannot grant access to others.
var foundryUserRoleId = '53ca6127-db72-4b80-b1b0-d745d6d5456d'

// Built-in "Foundry Agent Consumer" role: can talk to agents, cannot change or delete them.
var agentConsumerRoleId = 'eed3b665-ab3a-47b6-8f48-c9382fb1dad6'

var foundryName = '${workloadName}-foundry-${uniqueString(resourceGroup().id)}'

resource foundry 'Microsoft.CognitiveServices/accounts@2026-05-01' = {
  name: foundryName
  location: location
  tags: tags
  kind: 'AIServices'
  sku: {
    name: 'S0'
  }
  identity: {
    type: 'SystemAssigned'
  }
  properties: {
    allowProjectManagement: true
    customSubDomainName: foundryName
    disableLocalAuth: true // No keys: every caller must sign in with Entra.
    publicNetworkAccess: 'Enabled' // GitHub's machines connect over the internet.
  }
}

resource project 'Microsoft.CognitiveServices/accounts/projects@2026-05-01' = {
  parent: foundry
  name: 'factory'
  location: location
  tags: tags
  identity: {
    type: 'SystemAssigned'
  }
  properties: {}
}

resource model 'Microsoft.CognitiveServices/accounts/deployments@2026-05-01' = {
  parent: foundry
  name: 'gpt-6-luna'
  sku: {
    name: 'GlobalStandard'
    capacity: 50 // Speed limit, not a purchase. Billing is per token used.
  }
  properties: {
    model: {
      format: 'OpenAI'
      name: 'gpt-6-luna'
      version: '2026-09-22'
    }
    raiPolicyName: 'Microsoft.DefaultV2' // Azure's safety filter.
    versionUpgradeOption: 'OnceCurrentVersionExpired'
  }
  dependsOn: [
    project
  ]
}

// Developer. Waits for Luna because Azure rejects simultaneous changes to one account.
resource solModel 'Microsoft.CognitiveServices/accounts/deployments@2026-05-01' = {
  parent: foundry
  name: 'gpt-6.2-sol'
  sku: {
    name: 'GlobalStandard'
    capacity: 50
  }
  properties: {
    model: {
      format: 'OpenAI'
      name: 'gpt-6.2-sol'
      version: '2026-11-17'
    }
    raiPolicyName: 'Microsoft.DefaultV2'
    versionUpgradeOption: 'OnceCurrentVersionExpired'
  }
  dependsOn: [
    model
  ]
}

resource astraModel 'Microsoft.CognitiveServices/accounts/deployments@2026-05-01' = {
  parent: foundry
  name: 'gpt-6.3-astra'
  sku: {
    name: 'GlobalStandard'
    capacity: 150
  }
  properties: {
    model: {
      format: 'OpenAI'
      name: 'gpt-6.3-astra'
      version: '2026-12-11'
    }
    raiPolicyName: 'Microsoft.DefaultV2'
    versionUpgradeOption: 'OnceCurrentVersionExpired'
  }
  dependsOn: [
    solModel
  ]
}

// Whoever runs this deployment gets access, so no personal ID is stored in the repo.
resource ownerAccess 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(foundry.id, deployer().objectId, foundryUserRoleId)
  scope: foundry
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', foundryUserRoleId)
    principalId: deployer().objectId
    principalType: 'User'
  }
}

resource agentsIdentity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: '${workloadName}-agents'
  location: location
  tags: tags
}

// One at a time, because Azure refuses simultaneous changes to the same identity.
@batchSize(1)
resource githubTrust 'Microsoft.ManagedIdentity/userAssignedIdentities/federatedIdentityCredentials@2023-01-31' = [for repo in githubSubjects: {
  parent: agentsIdentity
  name: repo.name
  properties: {
    issuer: 'https://token.actions.githubusercontent.com'
    subject: repo.subject
    audiences: [
      'api://AzureADTokenExchange'
    ]
  }
}]

resource agentsAccess 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(project.id, agentsIdentity.id, agentConsumerRoleId)
  scope: project
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', agentConsumerRoleId)
    principalId: agentsIdentity.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

// Lets the release pipeline update the agents.
resource deployerAccess 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(project.id, deployerPrincipalId, foundryUserRoleId)
  scope: project
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', foundryUserRoleId)
    principalId: deployerPrincipalId
    principalType: 'ServicePrincipal'
  }
}

output projectEndpoint string = 'https://${foundryName}.services.ai.azure.com/api/projects/${project.name}'
