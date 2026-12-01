output "public_ip" {
  value       = oci_core_instance.control.public_ip
  description = "Point the API DNS record here and use it as the WireGuard endpoint."
}

output "instance_id" {
  value = oci_core_instance.control.id
}
