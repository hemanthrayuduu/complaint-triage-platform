# Done once, from a laptop, by the owner of the subscription. Nothing in here costs money. docs/AZURE.md has the steps.

terraform {
  required_version = "~> 1.17"
  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "5.16.0"
    }
  }
}

# The subscription comes from ARM_SUBSCRIPTION_ID, never from the default of the Azure CLI.
provider "azurerm" {
  features {}
  resource_provider_registrations = "none"
}

locals {
  location = "spaincentral"
  # How GitHub names this repository when it signs in: gh api repos/OWNER/NAME/actions/oidc/customization/sub
  repository = "repo:hemanthrayuduu@107310514/complaint-triage-platform@1517238675"
}

data "azurerm_subscription" "this" {}

# Keeps the identities below.
resource "azurerm_resource_group" "setup" {
  name     = "triage-setup"
  location = local.location
}

# Empty between runs. A run puts the registry and the cluster in here and removes them again.
resource "azurerm_resource_group" "demo" {
  name     = "triage-demo"
  location = local.location
}

resource "azurerm_user_assigned_identity" "this" {
  for_each = toset(["github", "cluster", "nodes"])

  name                = "triage-${each.key}"
  resource_group_name = azurerm_resource_group.setup.name
  location            = local.location
}

# GitHub signs in with a token that is only valid for one job, so no password is stored anywhere. Only jobs in these two
# environments can do it. "azure" waits for the owner's approval. "azure-cleanup" doesn't, because it only removes things.
resource "azurerm_federated_identity_credential" "run" {
  name                      = "run"
  user_assigned_identity_id = azurerm_user_assigned_identity.this["github"].id
  issuer                    = "https://token.actions.githubusercontent.com"
  audience                  = ["api://AzureADTokenExchange"]
  subject                   = "${local.repository}:environment:azure"
}

resource "azurerm_federated_identity_credential" "cleanup" {
  name                      = "cleanup"
  user_assigned_identity_id = azurerm_user_assigned_identity.this["github"].id
  issuer                    = "https://token.actions.githubusercontent.com"
  audience                  = ["api://AzureADTokenExchange"]
  subject                   = "${local.repository}:environment:azure-cleanup"

  # Azure accepts only one change at a time to the same identity.
  depends_on = [azurerm_federated_identity_credential.run]
}

# All rights are given here, so GitHub never needs the right to give any.
locals {
  identity = azurerm_user_assigned_identity.this
  rights = {
    github-changes-the-demo-group = {
      who = "github", role = "Contributor", where = azurerm_resource_group.demo.id
    }
    github-hands-over-the-cluster-identity = {
      who = "github", role = "Managed Identity Operator", where = local.identity["cluster"].id
    }
    github-hands-over-the-nodes-identity = {
      who = "github", role = "Managed Identity Operator", where = local.identity["nodes"].id
    }
    cluster-hands-over-the-nodes-identity = {
      who = "cluster", role = "Managed Identity Operator", where = local.identity["nodes"].id
    }
    nodes-pull-images = {
      who = "nodes", role = "AcrPull", where = azurerm_resource_group.demo.id
    }
  }
}

resource "azurerm_role_assignment" "this" {
  for_each = local.rights

  principal_id         = local.identity[each.value.who].principal_id
  principal_type       = "ServicePrincipal"
  role_definition_name = each.value.role
  scope                = each.value.where
}

# A safety net in case a cluster is ever left running. Azure reports costs about a day late. The second group is made by
# AKS and holds the virtual machine, which is most of the cost.
resource "azurerm_consumption_budget_subscription" "demo" {
  name            = "triage-demo"
  subscription_id = data.azurerm_subscription.this.id
  amount          = 3
  time_grain      = "Monthly"

  time_period {
    start_date = formatdate("YYYY-MM-01'T'00:00:00'Z'", plantimestamp())
  }

  filter {
    dimension {
      name   = "ResourceGroupName"
      values = [azurerm_resource_group.demo.name, "triage-demo-nodes"]
    }
  }

  notification {
    operator      = "GreaterThanOrEqualTo"
    threshold     = 100
    contact_roles = ["Owner"]
  }

  lifecycle {
    ignore_changes = [time_period]
  }
}

output "client_id" {
  description = "The identity that GitHub signs in with"
  value       = local.identity["github"].client_id
}
