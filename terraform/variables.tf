variable "prefix" {
  description = "Naming prefix for Azure resources"
  type        = string
  default     = "chaosplay"
}

variable "resource_group_name" {
  description = "Azure Resource Group name"
  type        = string
  default     = "rg-chaos-playground"
}

variable "location" {
  description = "Azure region (Central India / East US recommended for Azure for Students)"
  type        = string
  default     = "centralindia"
}

variable "environment" {
  description = "Environment label"
  type        = string
  default     = "dev"
}

variable "node_count" {
  description = "Initial AKS worker node count"
  type        = number
  default     = 2
}

variable "vm_size" {
  description = "AKS node VM SKU (Standard_B2s fits Azure for Students credits well)"
  type        = string
  default     = "Standard_B2s"
}
