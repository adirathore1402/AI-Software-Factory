using './main.bicep'

// Copy to main.local.bicepparam and replace the sample values before deploying.
param location = 'eastus'
param foundryLocation = 'eastus'
param resourceGroupName = 'rg-example'
param workloadName = 'example'

// Use the exact GitHub OIDC subjects for your environments.
param githubSubject = 'repo:OWNER@OWNER_ID/FACTORY@REPO_ID:environment:azure-dev'
param githubAgentsSubjects = [
  {
    name: 'factory'
    subject: 'repo:OWNER@OWNER_ID/FACTORY@REPO_ID:environment:factory'
  }
]

param monthlyBudget = 10
param budgetStartDate = '2026-01-01'
