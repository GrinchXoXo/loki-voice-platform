output "subdomains" {
  value = { for k, p in cloudflare_pages_project.this : k => p.subdomain }
}
