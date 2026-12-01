module "control_plane" {
  source              = "../../modules/oci-control-plane"
  compartment_ocid    = var.oci_compartment_ocid
  availability_domain = var.oci_availability_domain
  image_ocid          = var.oci_image_ocid
  ssh_public_key      = var.ssh_public_key
  admin_cidrs         = var.admin_cidrs
  api_domain          = var.api_domain
}

module "gpu_worker" {
  source             = "../../modules/aws-gpu-worker"
  vpc_id             = var.aws_vpc_id
  subnet_id          = var.aws_subnet_id
  hub_endpoint       = "${module.control_plane.public_ip}:51820"
  hub_public_key     = var.wireguard_hub_public_key
  budget_email       = var.budget_email
  monthly_budget_usd = var.gpu_monthly_budget_usd
}

module "frontends" {
  source     = "../../modules/cloudflare-pages"
  account_id = var.cloudflare_account_id
}
