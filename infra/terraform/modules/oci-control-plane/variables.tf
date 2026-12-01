variable "compartment_ocid" {
  type        = string
  description = "Compartment for every control-plane resource."
}

variable "availability_domain" {
  type        = string
  description = "AD with Ampere A1 capacity (Always Free)."
}

variable "image_ocid" {
  type        = string
  description = "Ubuntu 24.04 aarch64 image for the region."
}

variable "ssh_public_key" {
  type        = string
  description = "Operator SSH public key. Private keys never touch Terraform."
}

variable "admin_cidrs" {
  type        = list(string)
  description = "CIDRs allowed to SSH. Keep this to your own IP(s)."
  validation {
    condition     = alltrue([for c in var.admin_cidrs : c != "0.0.0.0/0"])
    error_message = "SSH must not be open to the world."
  }
}

variable "api_domain" {
  type        = string
  description = "Public hostname Caddy serves (e.g. api.example.com)."
}

variable "ocpus" {
  type    = number
  default = 2 # Always Free A1 allowance
}

variable "memory_gb" {
  type    = number
  default = 12
}

variable "wireguard_port" {
  type    = number
  default = 51820
}
