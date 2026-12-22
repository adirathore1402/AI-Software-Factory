targetScope = 'subscription'

@description('Region for every resource.')
param location string

@description('Resource group that holds everything the factory deploys.')
param resourceGroupName string

@description('Short name used as a prefix for resources.')
@minLength(3)
@maxLength(20)
param workloadName string

@description('GitHub OIDC subject allowed to deploy. Uses permanent owner and repo IDs, plus the environment name.')
param githubSubject string

@description('Monthly budget for this resource group, in the billing currency of the subscription.')
@minValue(1)
param monthlyBudget int

@description('First day of the month the budget starts, as yyyy-MM-01. Keep fixed after the first deployment.')
param budgetStartDate string

var tags = {
  project: workloadName
  managedBy: 'bicep'
}

resource rg 'Microsoft.Resources/resourceGroups@2024-03-01' = {
  name: resourceGroupName
  location: location
  tags: tags
}

module resources 'resources.bicep' = {
  name: 'factory-resources'
  scope: rg
  params: {
    location: location
    workloadName: workloadName
    githubSubject: githubSubject
    monthlyBudget: monthlyBudget
    budgetStartDate: budgetStartDate
    tags: tags
  }
}

output webAppName string = resources.outputs.webAppName
output webAppUrl string = resources.outputs.webAppUrl
