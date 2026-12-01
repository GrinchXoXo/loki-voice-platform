variable "name" {
  type    = string
  default = "loki-gpu-worker"
}

variable "instance_type" {
  type        = string
  default     = "g4dn.xlarge" # 1x T4: one live call at real time with headroom
  description = "GPU instance. g6.xlarge (L4) is the upgrade path."
}

variable "ami_name_filter" {
  type    = string
  default = "Deep Learning Base OSS Nvidia Driver GPU AMI (Ubuntu 22.04)*"
}

variable "subnet_id" {
  type        = string
  description = "Any subnet with outbound internet (public IP or NAT). No inbound rules are created."
}

variable "vpc_id" {
  type = string
}

variable "root_volume_gb" {
  type    = number
  default = 80 # model weights + CUDA image
}

variable "hub_endpoint" {
  type        = string
  description = "Control-plane public IP:port the worker dials for WireGuard."
}

variable "hub_public_key" {
  type        = string
  description = "Control plane WireGuard PUBLIC key (safe to store in state)."
}

variable "monthly_budget_usd" {
  type    = number
  default = 30
}

variable "budget_email" {
  type        = string
  description = "Where AWS Budgets sends the 80% / 100% alerts."
}

variable "idle_minutes" {
  type        = number
  default     = 30
  description = "Backstop: CloudWatch stops the instance after this long near-idle, even if the app-level autostop failed."
}
