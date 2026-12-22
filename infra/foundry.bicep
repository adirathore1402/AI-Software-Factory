param location string
param workloadName string
param tags object

// Built-in "Foundry User" role: can use and update agents, cannot grant access to others.
var foundryUserRoleId = '53ca6127-db72-4b80-b1b0-d745d6d5456d'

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
    versionUpgradeOption: 'OnceCurrentVersionExpired'
  }
  dependsOn: [
    project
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

output projectEndpoint string = 'https://${foundryName}.services.ai.azure.com/api/projects/${project.name}'
