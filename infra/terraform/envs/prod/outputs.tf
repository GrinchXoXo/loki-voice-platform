output "control_plane_ip" { value = module.control_plane.public_ip }
output "gpu_worker_instance_id" { value = module.gpu_worker.instance_id }
output "pages_subdomains" { value = module.frontends.subdomains }
