variable "project"     { type = string }
variable "environment" { type = string }
variable "owner"       { type = string }

variable "vpc_id"              { type = string }
variable "public_subnet_ids"   { type = list(string) }
variable "private_subnet_ids"  { type = list(string) }
variable "ecs_execution_role_arn" { type = string }
variable "ecs_task_role_arn"      { type = string }
variable "ecr_repository_url"     { type = string }
variable "grafana_image_tag"       { type = string; default = "latest" }
variable "grafana_domain"          { type = string }
variable "acm_certificate_arn"     { type = string }
variable "grafana_admin_secret_arn" { type = string }
