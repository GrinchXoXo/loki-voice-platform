variable "account_id" {
  type = string
}

variable "projects" {
  description = "Static front-ends: marketing site and admin console. Deployed by CI with wrangler."
  type = map(object({
    production_branch = string
  }))
  default = {
    "loki-site"  = { production_branch = "main" }
    "loki-admin" = { production_branch = "main" }
  }
}
