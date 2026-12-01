resource "cloudflare_pages_project" "this" {
  for_each          = var.projects
  account_id        = var.account_id
  name              = each.key
  production_branch = each.value.production_branch
}
