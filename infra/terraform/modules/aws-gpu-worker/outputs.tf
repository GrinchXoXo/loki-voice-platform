output "instance_id" {
  value       = aws_instance.worker.id
  description = "Set as AWS_WORKER_INSTANCE_ID on the control plane."
}

output "controller_user" {
  value = aws_iam_user.controller.name
}
