terraform {
  required_version = ">= 1.6"
  required_providers {
    oci        = { source = "oracle/oci", version = "~> 6.0" }
    aws        = { source = "hashicorp/aws", version = "~> 5.60" }
    cloudflare = { source = "cloudflare/cloudflare", version = "~> 4.40" }
  }
  # Remote state: copy backend.hcl.example to backend.hcl, then `terraform init -backend-config=backend.hcl`.
  backend "s3" {}
}

provider "oci" {
  region = var.oci_region
}

provider "aws" {
  region = var.aws_region
  default_tags {
    tags = { project = "loki-voice", managed_by = "terraform" }
  }
}

provider "cloudflare" {}
