variable "project"    { type = string; default = "botsv2" }
variable "owner"      { type = string; default = "sre-team" }
variable "aws_region" { type = string; default = "us-east-1" }

variable "github_org"  { type = string }
variable "github_repo" { type = string; default = "sre-detection-platform" }

variable "grafana_domain"       { type = string; description = "FQDN for Grafana (e.g. grafana.dev.example.com)" }
variable "acm_certificate_arn"  { type = string; description = "ACM certificate ARN for the ALB HTTPS listener" }
variable "grafana_admin_password" {
  type      = string
  sensitive = true
  description = "Initial Grafana admin password (stored in Secrets Manager)"
}
variable "grafana_image_tag" { type = string; default = "latest" }

variable "alert_emails" {
  type    = list(string)
  default = []
}
