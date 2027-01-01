# What one run creates in Azure. The workflow applies this, and its clean-up job removes everything again.

terraform {
  required_version = "~> 1.17"
  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "5.16.0"
    }
  }
}

provider "azurerm" {
  features {}
  resource_provider_registrations = "none"
}

variable "registry" {
  description = "The name of the image registry. It has to be unique in all of Azure."
  type        = string
}

locals {
  group    = "triage-demo"
  location = "spaincentral"
}

data "azurerm_user_assigned_identity" "this" {
  for_each = toset(["cluster", "nodes"])

  name                = "triage-${each.key}"
  resource_group_name = "triage-setup"
}

resource "azurerm_container_registry" "this" {
  name                 = var.registry
  resource_group_name  = local.group
  location             = local.location
  sku                  = "Basic"
  admin_enabled        = false
  role_assignment_mode = "LegacyRegistryPermissions"
}

resource "azurerm_kubernetes_cluster" "this" {
  name                = "triage"
  resource_group_name = local.group
  location            = local.location
  node_resource_group = "triage-demo-nodes"
  dns_prefix          = "triage"
  sku_tier            = "Free"

  # The same version as the throwaway cluster on GitHub. It lives for less than an hour, so it never updates itself.
  kubernetes_version      = "1.37"
  node_os_upgrade_channel = "None"

  # The largest machine that a student subscription allows here.
  default_node_pool {
    name            = "system"
    node_count      = 1
    vm_size         = "Standard_D4s_v4"
    os_disk_size_gb = 64
  }

  network_profile {
    network_plugin      = "azure"
    network_plugin_mode = "overlay"
  }

  node_provisioning_profile {
    mode = "Manual"
  }

  identity {
    type         = "UserAssigned"
    identity_ids = [data.azurerm_user_assigned_identity.this["cluster"].id]
  }

  # Was allowed to pull images during the setup, so nothing has to wait for new rights to take effect.
  kubelet_identity {
    user_assigned_identity_id = data.azurerm_user_assigned_identity.this["nodes"].id
    client_id                 = data.azurerm_user_assigned_identity.this["nodes"].client_id
    object_id                 = data.azurerm_user_assigned_identity.this["nodes"].principal_id
  }
}
