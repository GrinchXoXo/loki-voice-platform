# On-demand compute plane: a single GPU VM that is STOPPED unless a call is live.
#
# Defence in depth on cost (every layer can stop the box on its own):
#   1. API autostop: control plane calls StopInstances after WORKER_IDLE_STOP_SECONDS.
#   2. Worker dead-man switch: worker powers off after its own idle timeout.
#   3. instance_initiated_shutdown_behavior = "stop" so a poweroff never terminates it.
#   4. CloudWatch alarm below: near-zero GPU-box CPU for idle_minutes -> stop action.
#   5. AWS Budget alert at 80% / 100% of the monthly cap.

data "aws_ami" "gpu" {
  most_recent = true
  owners      = ["amazon"]
  filter {
    name   = "name"
    values = [var.ami_name_filter]
  }
  filter {
    name   = "architecture"
    values = ["x86_64"]
  }
}

data "aws_region" "current" {}
data "aws_caller_identity" "current" {}

resource "aws_security_group" "worker" {
  name        = "${var.name}-sg"
  description = "Zero inbound. The worker dials out to the WireGuard hub."
  vpc_id      = var.vpc_id

  egress {
    description = "WireGuard to hub, package mirrors, object storage for model weights"
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }
  # No ingress blocks on purpose. SSH is via SSM Session Manager.
}

resource "aws_iam_role" "worker" {
  name = "${var.name}-role"
  assume_role_policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Principal = { Service = "ec2.amazonaws.com" }, Action = "sts:AssumeRole" }]
  })
}

resource "aws_iam_role_policy_attachment" "ssm" {
  role       = aws_iam_role.worker.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

resource "aws_iam_instance_profile" "worker" {
  name = "${var.name}-profile"
  role = aws_iam_role.worker.name
}

resource "aws_instance" "worker" {
  ami                                  = data.aws_ami.gpu.id
  instance_type                        = var.instance_type
  subnet_id                            = var.subnet_id
  vpc_security_group_ids               = [aws_security_group.worker.id]
  iam_instance_profile                 = aws_iam_instance_profile.worker.name
  instance_initiated_shutdown_behavior = "stop"
  associate_public_ip_address          = true

  metadata_options {
    http_tokens = "required" # IMDSv2 only
  }

  root_block_device {
    volume_type           = "gp3"
    volume_size           = var.root_volume_gb
    encrypted             = true
    delete_on_termination = true
  }

  user_data = templatefile("${path.module}/user-data.sh.tftpl", {
    hub_endpoint   = var.hub_endpoint
    hub_public_key = var.hub_public_key
  })

  tags = { Name = var.name, "loki:role" = "gpu-worker" }

  lifecycle {
    # The API starts/stops this box; Terraform must not fight over its power state.
    ignore_changes = [ami, user_data]
  }
}

# Least-privilege identity for the control plane: describe/start/stop THIS instance only.
resource "aws_iam_user" "controller" {
  name = "${var.name}-controller"
}

resource "aws_iam_user_policy" "controller" {
  name = "start-stop-one-worker"
  user = aws_iam_user.controller.name
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      { Sid = "Describe", Effect = "Allow", Action = ["ec2:DescribeInstances", "ec2:DescribeInstanceStatus"], Resource = "*" },
      {
        Sid      = "PowerThisWorker"
        Effect   = "Allow"
        Action   = ["ec2:StartInstances", "ec2:StopInstances"]
        Resource = "arn:aws:ec2:${data.aws_region.current.name}:${data.aws_caller_identity.current.account_id}:instance/${aws_instance.worker.id}"
      }
    ]
  })
}
# Access keys for this user are created by hand and placed on the control plane only;
# creating them here would put the secret in Terraform state.

resource "aws_cloudwatch_metric_alarm" "idle_backstop" {
  alarm_name          = "${var.name}-idle-backstop"
  alarm_description   = "Stops the GPU worker if it sits near idle (app-level autostop failed)."
  namespace           = "AWS/EC2"
  metric_name         = "CPUUtilization"
  dimensions          = { InstanceId = aws_instance.worker.id }
  statistic           = "Maximum"
  period              = 300
  evaluation_periods  = ceil(var.idle_minutes / 5)
  threshold           = 3
  comparison_operator = "LessThanThreshold"
  treat_missing_data  = "notBreaching" # a stopped instance reports nothing: that's fine
  alarm_actions       = ["arn:aws:automate:${data.aws_region.current.name}:ec2:stop"]
}

resource "aws_budgets_budget" "gpu" {
  name         = "${var.name}-monthly"
  budget_type  = "COST"
  limit_amount = tostring(var.monthly_budget_usd)
  limit_unit   = "USD"
  time_unit    = "MONTHLY"

  dynamic "notification" {
    for_each = toset([80, 100])
    content {
      comparison_operator        = "GREATER_THAN"
      threshold                  = notification.value
      threshold_type             = "PERCENTAGE"
      notification_type          = "ACTUAL"
      subscriber_email_addresses = [var.budget_email]
    }
  }
}
