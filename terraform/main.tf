terraform {
  required_version = ">= 1.5.0"

  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 4.0"
    }
  }
}

provider "azurerm" {
  features {}
}

resource "azurerm_resource_group" "chaos" {
  name     = var.resource_group_name
  location = var.location

  tags = {
    project     = "chaos-engineering-playground"
    environment = var.environment
  }
}

resource "azurerm_virtual_network" "aks_vnet" {
  name                = "${var.prefix}-vnet"
  location            = azurerm_resource_group.chaos.location
  resource_group_name = azurerm_resource_group.chaos.name
  address_space       = ["10.20.0.0/16"]
}

resource "azurerm_subnet" "aks_subnet" {
  name                 = "${var.prefix}-aks-subnet"
  resource_group_name  = azurerm_resource_group.chaos.name
  virtual_network_name = azurerm_virtual_network.aks_vnet.name
  address_prefixes     = ["10.20.1.0/24"]
}

resource "azurerm_container_registry" "acr" {
  name                = replace("${var.prefix}acr", "-", "")
  resource_group_name = azurerm_resource_group.chaos.name
  location            = azurerm_resource_group.chaos.location
  sku                 = "Basic"
  admin_enabled       = false
}

resource "azurerm_kubernetes_cluster" "aks" {
  name                = "${var.prefix}-aks"
  location            = azurerm_resource_group.chaos.location
  resource_group_name = azurerm_resource_group.chaos.name
  dns_prefix          = "${var.prefix}-dns"

  default_node_pool {
    name           = "system"
    node_count     = var.node_count
    vm_size        = var.vm_size # Student-friendly default: Standard_B2s
    vnet_subnet_id = azurerm_subnet.aks_subnet.id
    auto_scaling_enabled = true
    min_count      = 1
    max_count      = 3
  }

  identity {
    type = "SystemAssigned"
  }

  network_profile {
    network_plugin = "azure"
    service_cidr   = "10.21.0.0/16"
    dns_service_ip = "10.21.0.10"
  }

  tags = {
    project     = "chaos-engineering-playground"
    environment = var.environment
  }
}

resource "azurerm_role_assignment" "aks_acr_pull" {
  principal_id                     = azurerm_kubernetes_cluster.aks.kubelet_identity[0].object_id
  role_definition_name             = "AcrPull"
  scope                            = azurerm_container_registry.acr.id
  skip_service_principal_aad_check = true
}
