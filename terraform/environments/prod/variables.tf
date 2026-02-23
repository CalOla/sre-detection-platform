variable "project"    { type = string; default = "botsv2" }
variable "owner"      { type = string; default = "sre-team" }
variable "aws_region" { type = string; default = "us-east-1" }

variable "github_org"  { type = string }
variable "github_repo" { type = string; default = "sre-detection-platform" }

variable "grafana_domain" {
  type        = string
  description = "FQDN for Grafana (e.g. grafana.example.com)"
}

variable "acm_certificate_arn" {
  type        = string
  description = "ACM certificate ARN for the ALB HTTPS listener"
}

variable "grafana_admin_password" {
  type        = string
  sensitive   = true
  description = "Initial Grafana admin password (stored in Secrets Manager)"
}

variable "grafana_image_tag" {
  type    = string
  default = "latest"
}

variable "alert_emails" {
  type    = list(string)
  default = []
}

# Prod-only: larger instance for real data volumes
variable "opensearch_instance_type" {
  type        = string
  default     = "t3.medium.search"
  description = "OpenSearch instance type. t3.medium.search recommended for prod (4GB RAM)."
}

variable "opensearch_volume_size_gb" {
  type        = number
  default     = 50
  description = "EBS volume size in GB per data node."
}

variable "opensearch_instance_count" {
  type        = number
  default     = 2
  description = "Number of data nodes. 2 for prod HA across 2 AZs."
}
