variable "oci_region" { type = string }
variable "oci_compartment_ocid" { type = string }
variable "oci_availability_domain" { type = string }
variable "oci_image_ocid" { type = string }
variable "ssh_public_key" { type = string }
variable "admin_cidrs" { type = list(string) }
variable "api_domain" { type = string }

variable "aws_region" {
  type    = string
  default = "eu-west-1"
}
variable "aws_vpc_id" { type = string }
variable "aws_subnet_id" { type = string }
variable "wireguard_hub_public_key" { type = string }
variable "budget_email" { type = string }
variable "gpu_monthly_budget_usd" {
  type    = number
  default = 30
}

variable "cloudflare_account_id" { type = string }
