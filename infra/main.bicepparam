using 'main.bicep'

param location = 'centralindia'
param foundryLocation = 'northcentralus'
param resourceGroupName = 'rg-ai-factory-dev'
param workloadName = 'ai-factory'
param githubSubject = 'repo:adirathore1402@150662857/AI-Software-Factory@1506581729:environment:azure-dev'
param githubAgentsSubjects = [
  {
    name: 'github-actions'
    subject: 'repo:adirathore1402@150662857/AI-Software-Factory@1506581729:environment:factory'
  }
  {
    name: 'expense-tracker'
    subject: 'repo:adirathore1402@150662857/expense-tracker@1507682276:environment:factory'
  }
]
param monthlyBudget = 1000 // INR, the subscription's billing currency
param budgetStartDate = '2026-12-01'
