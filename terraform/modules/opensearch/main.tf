terraform {
  required_providers {
    aws = { source = "hashicorp/aws", version = "~> 5.0" }
  }
}

data "aws_region" "current" {}
data "aws_caller_identity" "current" {}

locals {
  common_tags = {
    Project     = var.project
    Environment = var.environment
    Owner       = var.owner
    ManagedBy   = "terraform"
  }
}

# ---------------------------------------------------------------------------
# Security Group — only ECS tasks and data-loader may reach OpenSearch on 443
# ---------------------------------------------------------------------------
resource "aws_security_group" "opensearch" {
  name        = "${var.project}-${var.environment}-opensearch-sg"
  description = "OpenSearch Service: allow HTTPS from authorized SGs only"
  vpc_id      = var.vpc_id

  ingress {
    description     = "HTTPS from ECS tasks (Grafana)"
    from_port       = 443
    to_port         = 443
    protocol        = "tcp"
    security_groups = var.allowed_security_group_ids
  }

  egress {
    description = "Unrestricted egress"
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = merge(local.common_tags, { Name = "${var.project}-${var.environment}-opensearch-sg" })
}

# ---------------------------------------------------------------------------
# CloudWatch Log Group for OpenSearch slow logs
# ---------------------------------------------------------------------------
resource "aws_cloudwatch_log_group" "opensearch_slow" {
  name              = "/aws/opensearch/${var.project}-${var.environment}/slow-logs"
  retention_in_days = 14
  tags              = local.common_tags
}

resource "aws_cloudwatch_log_resource_policy" "opensearch" {
  policy_name = "${var.project}-${var.environment}-opensearch-log-policy"
  policy_document = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "es.amazonaws.com" }
      Action    = ["logs:PutLogEvents", "logs:CreateLogStream"]
      Resource  = "${aws_cloudwatch_log_group.opensearch_slow.arn}:*"
    }]
  })
}

# ---------------------------------------------------------------------------
# OpenSearch Service Domain
# ---------------------------------------------------------------------------
resource "aws_opensearch_domain" "main" {
  domain_name    = "${var.project}-${var.environment}"
  engine_version = "OpenSearch_2.13"

  cluster_config {
    instance_count = var.instance_count
    instance_type  = var.instance_type
  }

  ebs_options {
    ebs_enabled = true
    volume_type = "gp3"
    volume_size = var.volume_size_gb
    throughput  = 125
  }

  vpc_options {
    # Single-AZ for dev (cost); use both isolated subnets for prod
    subnet_ids         = [var.isolated_subnet_ids[0]]
    security_group_ids = [aws_security_group.opensearch.id]
  }

  encrypt_at_rest {
    enabled = true
  }

  node_to_node_encryption {
    enabled = true
  }

  domain_endpoint_options {
    enforce_https       = true
    tls_security_policy = "Policy-Min-TLS-1-2-2019-07"
  }

  advanced_security_options {
    enabled                        = true
    internal_user_database_enabled = false
    master_user_options {
      master_user_arn = var.master_user_arn
    }
  }

  log_publishing_options {
    log_type                 = "INDEX_SLOW_LOGS"
    cloudwatch_log_group_arn = aws_cloudwatch_log_group.opensearch_slow.arn
  }

  access_policies = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { AWS = var.master_user_arn }
      Action    = "es:*"
      Resource  = "arn:aws:es:${data.aws_region.current.name}:${data.aws_caller_identity.current.account_id}:domain/${var.project}-${var.environment}/*"
    }]
  })

  tags = local.common_tags
}
